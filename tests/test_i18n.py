from __future__ import annotations

import html
import io
import json
import re
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from contextlib import redirect_stdout
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterator

from irpf_local.audit import run_audit
from irpf_local.cli import main
from irpf_local.dossie import render_dossie_html
from irpf_local.i18n import (
    format_amount,
    format_brl,
    format_percent,
    format_qty,
    localize_error,
    normalize_lang,
    parse_lang,
)
from irpf_local.web_api import rules_payload
from irpf_local.web_server import make_server

WEB_DIR = Path(__file__).resolve().parents[1] / "src" / "irpf_local" / "web"

# Function words and tax terms that only occur in Portuguese text.
PORTUGUESE = re.compile(
    r"\b(não|você|mês|meses|ação|ações|arquivo|valor|valores|isento|isenção|prejuízo|ganhos?|vendas?|custo|"
    r"quantidade|alíquota|dedução|deduções|regras|declaração|imposto|renda|lei|até|acima|abaixo|sobre|para|"
    r"com|pelo|pela|do|da|dos|das|em|um|uma|de)\b",
    re.IGNORECASE,
)
MONEY = re.compile(r"-?\d+\.\d{2,}")

DEMO_ENDPOINTS = (
    "/api/b3-demo",
    "/api/deducoes-demo",
    "/api/cripto-demo",
    "/api/exterior-demo",
    "/api/pgd-completo-demo",
    "/api/audit-demo",
)


def _dictionaries() -> dict[str, dict[str, str]]:
    text = (WEB_DIR / "i18n.js").read_text(encoding="utf-8")
    return json.loads(text[text.index("{") : text.rindex("}") + 1])


def _strings(node: Any, key: str = "") -> Iterator[tuple[str, str]]:
    if isinstance(node, dict):
        for name, value in node.items():
            yield from _strings(value, name)
    elif isinstance(node, list):
        for value in node:
            yield from _strings(value, key)
    elif isinstance(node, str):
        yield key, node


class DictionaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.words = _dictionaries()
        cls.page = (WEB_DIR / "index.html").read_text(encoding="utf-8")
        cls.script = (WEB_DIR / "app.js").read_text(encoding="utf-8")

    def test_languages_have_the_same_keys_and_placeholders(self) -> None:
        self.assertEqual(set(self.words), {"pt-BR", "en"})
        portuguese, english = self.words["pt-BR"], self.words["en"]
        self.assertEqual(set(portuguese), set(english))
        for key, text in portuguese.items():
            self.assertTrue(text.strip(), key)
            self.assertTrue(english[key].strip(), key)
            self.assertEqual(
                set(re.findall(r"\{(\w+)\}", text)),
                set(re.findall(r"\{(\w+)\}", english[key])),
                key,
            )

    def test_every_referenced_key_exists(self) -> None:
        prefixes = "|".join(sorted({key.split(".")[0] for key in self.words["en"]}))
        used = set(re.findall(rf'"((?:{prefixes})\.\w+)"', self.script + self.page))
        self.assertGreater(len(used), 200)
        self.assertEqual(used - set(self.words["en"]), set())
        for module in re.findall(r'data-nav="([a-z0-9]+)"', self.page):
            self.assertIn(f"nav.{module}", self.words["en"])

    def test_page_ships_the_portuguese_dictionary_as_fallback(self) -> None:
        pairs = re.findall(r'data-i18n="([^"]+)"[^>]*>([^<]*)<', self.page)
        self.assertGreater(len(pairs), 100)
        for key, text in pairs:
            self.assertEqual(html.unescape(text), self.words["pt-BR"][key], key)

    def test_english_interface_has_no_portuguese(self) -> None:
        # Brazilian names that stay in Portuguese, each explained in English next to them.
        names = re.compile(
            r"Completa|Simplificada|Malha Fina|Receita Federal|compra \(buy\)|venda \(sell\)",
            re.IGNORECASE,
        )
        for key, text in self.words["en"].items():
            self.assertIsNone(PORTUGUESE.search(names.sub("", text)), f"{key}: {text}")

    def test_visible_upload_headers_and_portuguese_labels(self) -> None:
        self.assertNotIn('<code lang="pt-BR">', self.page)
        for key, text in self.words["pt-BR"].items():
            self.assertNotRegex(re.sub(r"\{\w+\}", "", text.lower()), r"\b(day trade|offline|checklist|file|copy|tax|download|upload)\b", key)
        for key in ("column.b3_date", "column.b3_price", "column.asset", "column.quantity", "column.side"):
            self.assertNotEqual(self.words["pt-BR"][key], self.words["en"][key])
            self.assertIn(f'data-i18n="{key}"', self.page)

    def test_brazilian_concepts_are_explained_in_english(self) -> None:
        text = "\n".join(self.words["en"].values())
        for phrase in (
            "PGD (Receita Federal desktop app)",
            "DARF 6015 (monthly variable-income tax slip)",
            "Malha Fina (tax audit hold)",
            "Completa vs. Simplificada",
        ):
            self.assertIn(phrase, text)

    def test_language_resolution_order(self) -> None:
        boot = (WEB_DIR / "boot.js").read_text(encoding="utf-8")
        steps = [boot.index(step) for step in ('get("lang")', "irpf-local-lang", "navigator.language")]
        self.assertEqual(steps, sorted(steps))


class FormattingTests(unittest.TestCase):
    def test_language_codes(self) -> None:
        for value in ("en", "EN", "en-US", "en_GB"):
            self.assertEqual(parse_lang(value), "en")
        for value in ("pt", "pt-BR", "pt_br", "PT-PT"):
            self.assertEqual(parse_lang(value), "pt-BR")
        for value in (None, "", "fr", 5):
            self.assertIsNone(parse_lang(value))
            self.assertEqual(normalize_lang(value), "pt-BR")

    def test_numbers_follow_the_language_without_floats(self) -> None:
        self.assertEqual(format_brl("1234567.89", "pt-BR"), "R$ 1.234.567,89")
        self.assertEqual(format_brl("1234567.89", "en"), "R$ 1,234,567.89")
        self.assertEqual(format_amount(Decimal("99999999999999999.99"), "en"), "99,999,999,999,999,999.99")
        self.assertEqual(format_qty("0.1500", "pt-BR"), "0,15")
        self.assertEqual(format_percent("0.0921", "en"), "9.21%")
        self.assertEqual(format_percent("0.0921", "pt-BR"), "9,21%")


class LocalizedApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = make_server("127.0.0.1", 0)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        host, port = cls.server.server_address[:2]
        cls.base = f"http://{host}:{port}"

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)

    def _post(self, path: str, body: Any = None, headers: dict[str, str] | None = None) -> tuple[int, str]:
        data = body if isinstance(body, bytes) else json.dumps(body or {}).encode("utf-8")
        request = urllib.request.Request(
            self.base + path,
            data=data,
            headers={"Content-Type": "application/json", "X-IRPF-Token": self.server.token, **(headers or {})},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                return response.status, response.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read().decode("utf-8")

    def test_language_changes_words_but_never_amounts(self) -> None:
        for path in DEMO_ENDPOINTS:
            with self.subTest(path=path):
                default = json.loads(self._post(path)[1])
                portuguese = json.loads(self._post(f"{path}?lang=pt-BR")[1])
                english = json.loads(self._post(f"{path}?lang=en")[1])
                self.assertEqual(default, portuguese)
                self.assertNotEqual(default, english)
                self.assertLessEqual(set(default), set(english))

                def amounts(payload: Any) -> list[tuple[str, str]]:
                    return [(key, text) for key, text in _strings(payload) if MONEY.fullmatch(text)]

                self.assertTrue(amounts(default))
                self.assertEqual(amounts(default), amounts(english))

    def test_english_payloads_have_no_portuguese(self) -> None:
        # The PGD text is pasted into a Brazilian form, so it stays in Portuguese on purpose.
        # "texto" and "csv" repeat it inside the exported files.
        official = {"discriminacao", "texto", "csv", "idioma"}
        requests = [(path, None) for path in DEMO_ENDPOINTS]
        requests.append(("/api/simular-2026", {"renda_mensal": "6500.00", "dividendos_mensais": "55000.00"}))
        for path, body in requests:
            payload = json.loads(self._post(f"{path}?lang=en", body)[1])
            for key, text in _strings(payload):
                if key in official or re.fullmatch(r"[a-z0-9_]+", text):
                    continue
                self.assertIsNone(PORTUGUESE.search(text), f"{path} {key}: {text}")

    def test_both_languages_in_findings_warnings_and_exported_prose(self) -> None:
        for lang, cap, forbidden in (
            ("en", "R$ 3,561.50", r"\b(imposto|código|isenção|vendas|teto|despesas|mês|ano|lei|não)\b"),
            ("pt-BR", "R$ 3.561,50", r"\b(tax|sales|exempt|above|cap|income|threshold|loss|rate|cliff|day trade|bucket|checklist)\b"),
        ):
            audit = json.loads(self._post(f"/api/audit-demo?lang={lang}")[1])
            self.assertIn(cap, audit["deducoes"]["avisos"][0])
            self.assertIn(cap, audit["texto"])
            for key, text in _strings(audit):
                if key in {"discriminacao", "csv"} or re.fullmatch(r"[a-z0-9_]+", text):
                    continue
                for line in text.splitlines():
                    if line.startswith("PGD text (Portuguese):"):
                        continue
                    self.assertNotRegex(line.lower(), forbidden, key)
                    self.assertNotRegex(line, r"\b(True|False)\b", key)

    def test_rules_reference_is_fully_translated(self) -> None:
        for key, text in _strings(rules_payload(lang="en")):
            if not re.fullmatch(r"[a-z0-9_]+", text):
                self.assertIsNone(PORTUGUESE.search(text), f"{key}: {text}")
        self.assertEqual(rules_payload(), rules_payload(lang="pt-BR"))

    def test_pgd_description_keeps_the_official_text(self) -> None:
        portuguese = json.loads(self._post("/api/pgd-completo-demo")[1])["bens_e_direitos"]
        english = json.loads(self._post("/api/pgd-completo-demo?lang=en")[1])["bens_e_direitos"]
        for before, after in zip(portuguese, english, strict=True):
            self.assertEqual(before["discriminacao"], after["discriminacao"])
            self.assertNotEqual(after["discriminacao"], after["discriminacao_traduzida"])

    def test_language_in_the_json_body_and_query_precedence(self) -> None:
        body = {"renda_mensal": "6500.00", "lang": "en"}
        in_body = json.loads(self._post("/api/simular-2026", body)[1])
        in_query = json.loads(self._post("/api/simular-2026?lang=en", {"renda_mensal": "6500.00"})[1])
        self.assertEqual(in_body, in_query)
        both = json.loads(self._post("/api/simular-2026?lang=pt", body)[1])
        self.assertNotEqual(both, in_body)
        status, raw = self._post("/api/simular-2026?lang=xx", {"renda_mensal": "6500.00"})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(raw), both)

    def test_errors_are_localized_only_when_a_language_is_given(self) -> None:
        upload = {"Content-Type": "application/octet-stream", "X-Filename": "quebrado.xlsx"}
        original = json.loads(self._post("/api/b3-upload", b"nada", upload)[1])
        self.assertEqual(set(original), {"ok", "erro"})
        english = json.loads(self._post("/api/b3-upload?lang=en", b"nada", upload)[1])
        self.assertIn("not a valid .xlsx", english["erro"])
        portuguese = json.loads(self._post("/api/b3-upload?lang=pt-BR", b"nada", upload)[1])
        self.assertIn("planilha .xlsx válida", portuguese["erro"])
        for payload in (english, portuguese):
            self.assertNotIn("Traceback", payload["erro"])
            self.assertNotIn(tempfile.gettempdir(), payload["erro"])
        self.assertTrue(localize_error("falha que ninguém previu", "en"))
        self.assertIsNone(PORTUGUESE.search(localize_error("falha que ninguém previu", "en")))

    def test_dossier_follows_the_language(self) -> None:
        english = self._post("/api/dossie-demo?lang=en")[1]
        self.assertIn("<html lang='en'>", english)
        self.assertIn("Tax Dossier 2026", english)
        self.assertIn("R$ 17,244.34", english)
        self.assertNotIn(" style=", english)
        visible = html.unescape(re.sub(r"<[^>]+>", "\n", re.sub(r"(?s)<style>.*?</style>", "", english)))
        names = re.compile(r"Completa|Simplificada|Receita Federal|malha fina", re.IGNORECASE)
        for line in filter(None, map(str.strip, visible.splitlines())):
            self.assertIsNone(PORTUGUESE.search(names.sub("", line)), line)
        portuguese = self._post("/api/dossie-demo")[1]
        self.assertIn("<html lang='pt-BR'>", portuguese)
        self.assertIn("R$ 17.244,34", portuguese)
        self.assertNotIn(">True<", portuguese)
        self.assertNotIn(">False<", portuguese)

    def test_cli_audit_language(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "dossier.html"
            with redirect_stdout(io.StringIO()) as output:
                self.assertEqual(main(["audit", "--demo", "--lang", "en", "--export-html", str(target)]), 0)
            self.assertIn("Tax Dossier 2026", target.read_text(encoding="utf-8"))
            self.assertNotIn("achados", output.getvalue().lower())

    def test_dossier_uses_the_language_of_the_audit(self) -> None:
        self.assertIn("<html lang='en'>", render_dossie_html(run_audit(demo=True, lang="en")))
        self.assertIn("<html lang='pt-BR'>", render_dossie_html(run_audit(demo=True)))


if __name__ == "__main__":
    unittest.main()
