"""Corporate actions, B3 proventos, and the combined local ledger."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from irpf_local.decimal_utils import ZERO, to_decimal
from irpf_local.normalize import TradeEvent, classify_ticker
from irpf_local.rules_loader import load_assets, load_rules

SPLIT_TOKENS = {
    "desdobramento",
    "desdobro",
    "split",
    "desdobramento de acoes",
    "desdobramento de ações",
}
REVERSE_TOKENS = {
    "grupamento",
    "inplit",
    "grupamento de acoes",
    "grupamento de ações",
    "reverse split",
    "reverse_split",
}
BONUS_TOKENS = {
    "bonificacao",
    "bonificação",
    "bonificacao em ativos",
    "bonificação em ativos",
    "bonus",
    "bonificacao de acoes",
    "bonificação de ações",
}
DIVIDEND_TOKENS = {
    "dividendo",
    "dividendos",
    "lucro",
    "lucros",
    "dividendo/rendimento",
}
JCP_TOKENS = {
    "jcp",
    "juros sobre capital proprio",
    "juros sobre capital próprio",
    "jscp",
    "juros s/ capital proprio",
    "juros s/ capital próprio",
}
FII_INCOME_TOKENS = {
    "rendimento",
    "rendimentos",
    "rendimento de fii",
    "rendimento fii",
    "rendimento fiagro",
}
TRADE_BUY_TOKENS = {"c", "compra", "buy", "c.", "débito", "debito"}
TRADE_SELL_TOKENS = {"v", "venda", "sell", "v.", "crédito", "credito"}


def _fold(text: str) -> str:
    return " ".join(text.strip().casefold().replace("_", " ").split())


def classify_movimento(raw: str) -> str | None:
    """Return a ledger kind for a B3 movement or CSV tipo label."""
    token = _fold(raw)
    if not token:
        return None
    if token in TRADE_BUY_TOKENS or token.startswith("compra"):
        return "compra"
    if token in TRADE_SELL_TOKENS or token.startswith("venda"):
        return "venda"
    if token in SPLIT_TOKENS or token.startswith("desdobr"):
        return "desdobramento"
    if token in REVERSE_TOKENS or token.startswith("grupamento") or token.startswith("inplit"):
        return "grupamento"
    if token in BONUS_TOKENS or token.startswith("bonifica"):
        return "bonificacao"
    if token in JCP_TOKENS or "capital proprio" in token or "capital próprio" in token:
        return "jcp"
    if token in FII_INCOME_TOKENS or token.startswith("rendimento"):
        return "rendimento_fii"
    if token in DIVIDEND_TOKENS or token.startswith("dividendo"):
        return "dividendo"
    return None


@dataclass(frozen=True)
class CorporateAction:
    data: date
    ticker: str
    tipo: str
    fator: Decimal
    quantidade: Decimal
    custo_unitario: Decimal
    instituicao: str
    observacao: str
    classe: str
    source: str

    def dedup_key(self) -> tuple[str, ...]:
        return (
            self.data.isoformat(),
            self.ticker,
            self.tipo,
            format(self.fator, "f"),
            format(self.quantidade, "f"),
            format(self.custo_unitario, "f"),
            self.instituicao,
            self.observacao,
        )


@dataclass(frozen=True)
class ProventoEvent:
    data: date
    ticker: str
    tipo: str
    quantidade: Decimal
    valor_bruto: Decimal
    valor_liquido: Decimal
    irrf: Decimal
    pagador: str
    instituicao: str
    classe: str
    source: str

    def dedup_key(self) -> tuple[str, ...]:
        return (
            self.data.isoformat(),
            self.ticker,
            self.tipo,
            format(self.quantidade, "f"),
            format(self.valor_bruto, "f"),
            format(self.valor_liquido, "f"),
            format(self.irrf, "f"),
            self.pagador,
            self.instituicao,
        )


@dataclass
class B3Ledger:
    trades: list[TradeEvent] = field(default_factory=list)
    acoes_corporativas: list[CorporateAction] = field(default_factory=list)
    proventos: list[ProventoEvent] = field(default_factory=list)

    def extend(self, other: B3Ledger) -> None:
        self.trades.extend(other.trades)
        self.acoes_corporativas.extend(other.acoes_corporativas)
        self.proventos.extend(other.proventos)

    def sort(self) -> None:
        self.trades.sort(key=lambda item: (item.data, item.ticker, item.lado, item.instituicao))
        self.acoes_corporativas.sort(key=lambda item: (item.data, item.ticker, item.tipo))
        self.proventos.sort(key=lambda item: (item.data, item.ticker, item.tipo, item.pagador))

    def dedup(self) -> None:
        trades: list[TradeEvent] = []
        seen_trades: set[tuple[str, ...]] = set()
        for event in self.trades:
            key = event.dedup_key()
            if key in seen_trades:
                continue
            seen_trades.add(key)
            trades.append(event)
        actions: list[CorporateAction] = []
        seen_actions: set[tuple[str, ...]] = set()
        for event in self.acoes_corporativas:
            key = event.dedup_key()
            if key in seen_actions:
                continue
            seen_actions.add(key)
            actions.append(event)
        proventos: list[ProventoEvent] = []
        seen_proventos: set[tuple[str, ...]] = set()
        for event in self.proventos:
            key = event.dedup_key()
            if key in seen_proventos:
                continue
            seen_proventos.add(key)
            proventos.append(event)
        self.trades = trades
        self.acoes_corporativas = actions
        self.proventos = proventos

    def filter_until(self, until: date | None) -> B3Ledger:
        if until is None:
            return self
        return B3Ledger(
            trades=[item for item in self.trades if item.data <= until],
            acoes_corporativas=[item for item in self.acoes_corporativas if item.data <= until],
            proventos=[item for item in self.proventos if item.data <= until],
        )


def jcp_aliquota(rules: dict | None = None) -> Decimal:
    payload = rules or load_rules()
    return to_decimal(payload["jcp"]["irrf_aliquota"], name="jcp.irrf_aliquota")


def normalize_corporate_action(
    *,
    data: date,
    ticker: str,
    tipo: str,
    fator: Decimal | None = None,
    quantidade: Decimal | None = None,
    custo_unitario: Decimal | None = None,
    instituicao: str = "",
    observacao: str = "",
    source: str = "",
    assets: dict | None = None,
) -> CorporateAction:
    kind = classify_movimento(tipo) or tipo.strip().casefold()
    if kind not in {"desdobramento", "grupamento", "bonificacao"}:
        raise ValueError(f"evento corporativo não reconhecido: {tipo}")
    code = ticker.strip().upper()
    factor = to_decimal(fator if fator is not None else "0", name="fator")
    qty = to_decimal(quantidade if quantidade is not None else "0", name="quantidade")
    cost = to_decimal(custo_unitario if custo_unitario is not None else "0", name="custo_unitario")
    if kind in {"desdobramento", "grupamento"}:
        if factor <= 0 and qty > 0:
            factor = qty
        if factor <= 1 and kind == "desdobramento":
            raise ValueError("desdobramento exige fator maior que 1")
        if factor <= 1 and kind == "grupamento":
            raise ValueError("grupamento exige fator maior que 1")
        qty = ZERO
        cost = ZERO
    else:
        if qty <= 0:
            raise ValueError("bonificação exige quantidade positiva")
        if cost < 0:
            raise ValueError("custo atribuído da bonificação não pode ser negativo")
        factor = ZERO
    return CorporateAction(
        data=data,
        ticker=code,
        tipo=kind,
        fator=factor,
        quantidade=qty,
        custo_unitario=cost,
        instituicao=instituicao.strip(),
        observacao=observacao.strip(),
        classe=classify_ticker(code, assets if assets is not None else load_assets()),
        source=source,
    )


def normalize_provento(
    *,
    data: date,
    ticker: str,
    tipo: str,
    quantidade: Decimal | None = None,
    valor: Decimal | None = None,
    valor_bruto: Decimal | None = None,
    valor_liquido: Decimal | None = None,
    irrf: Decimal | None = None,
    pagador: str = "",
    instituicao: str = "",
    source: str = "",
    assets: dict | None = None,
    rules: dict | None = None,
) -> ProventoEvent:
    kind = classify_movimento(tipo) or tipo.strip().casefold()
    if kind == "rendimento_fii":
        mapped = "rendimento_fii"
    elif kind in {"dividendo", "jcp"}:
        mapped = kind
    else:
        raise ValueError(f"provento não reconhecido: {tipo}")
    code = ticker.strip().upper()
    classe = classify_ticker(code, assets if assets is not None else load_assets())
    if mapped == "dividendo" and classe in {"fii", "fiagro"}:
        mapped = "rendimento_fii"
    qty = to_decimal(quantidade if quantidade is not None else "0", name="quantidade")
    bruto = valor_bruto
    liquido = valor_liquido
    withheld = irrf
    if bruto is None and liquido is None:
        if valor is None:
            raise ValueError(f"provento {code} sem valor")
        amount = to_decimal(valor, name="valor")
        if mapped == "jcp":
            liquido = amount
        else:
            bruto = amount
            liquido = amount
    if bruto is not None:
        bruto = to_decimal(bruto, name="valor_bruto")
    if liquido is not None:
        liquido = to_decimal(liquido, name="valor_liquido")
    if withheld is not None:
        withheld = to_decimal(withheld, name="irrf")
    if mapped == "jcp":
        rate = jcp_aliquota(rules)
        if bruto is None and liquido is not None:
            if rate >= 1:
                raise ValueError("alíquota de IRRF sobre JCP inválida")
            bruto = liquido / (Decimal("1") - rate)
        if liquido is None and bruto is not None:
            liquido = bruto * (Decimal("1") - rate)
        if withheld is None and bruto is not None and liquido is not None:
            withheld = bruto - liquido
    else:
        if bruto is None:
            bruto = liquido if liquido is not None else ZERO
        if liquido is None:
            liquido = bruto
        if withheld is None:
            withheld = bruto - liquido if bruto is not None and liquido is not None else ZERO
    assert bruto is not None and liquido is not None and withheld is not None
    if bruto < 0 or liquido < 0 or withheld < 0:
        raise ValueError("valores de provento não podem ser negativos")
    payer = (pagador or instituicao or code).strip()
    return ProventoEvent(
        data=data,
        ticker=code,
        tipo=mapped,
        quantidade=qty,
        valor_bruto=bruto,
        valor_liquido=liquido,
        irrf=withheld,
        pagador=payer,
        instituicao=instituicao.strip(),
        classe=classe,
        source=source,
    )
