"""Safe version and rules status helper. Online checks are opt-in only."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

from irpf_local import __version__
from irpf_local.rules_loader import RulesError, check_rules

RELEASES_URL = "https://api.github.com/repos/arthurffht/irpf-local/releases/latest"
INSTALL_COMMAND = "pip install --upgrade git+https://github.com/arthurffht/irpf-local.git"
USER_AGENT = f"irpf-local/{__version__}"


def _parse_version(text: str) -> tuple[int, ...]:
    cleaned = text.strip().lstrip("vV")
    parts: list[int] = []
    for chunk in cleaned.split("."):
        digits = "".join(ch for ch in chunk if ch.isdigit())
        if not digits:
            break
        parts.append(int(digits))
    return tuple(parts) if parts else (0,)


def installed_status() -> dict[str, Any]:
    try:
        rules = check_rules()
        rules_status = {
            "ok": True,
            "ano_calendario": rules["ano_calendario"],
            "versao": rules["versao"],
            "darf": rules["darf"],
        }
    except RulesError as exc:
        rules_status = {"ok": False, "erro": str(exc)}
    return {
        "versao_instalada": __version__,
        "regras": rules_status,
        "comando_atualizacao": INSTALL_COMMAND,
        "rede": "desligada",
    }


def format_offline_report(status: dict[str, Any] | None = None) -> str:
    status = status or installed_status()
    rules = status["regras"]
    if rules.get("ok"):
        rules_line = (
            f"regras empacotadas: ano {rules['ano_calendario']} "
            f"versão {rules['versao']} DARF {rules['darf']} (íntegras)"
        )
    else:
        rules_line = f"regras empacotadas: falha ({rules.get('erro', 'erro')})"
    return "\n".join(
        [
            f"irpf-local {status['versao_instalada']}",
            rules_line,
            "consulta online: desligada (use --check-online para autorizar)",
            f"atualização: {status['comando_atualizacao']}",
        ]
    )


def check_online(*, timeout: float = 5.0, opener: Any = None) -> dict[str, Any]:
    request = urllib.request.Request(
        RELEASES_URL,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": USER_AGENT,
        },
        method="GET",
    )
    open_fn = opener or urllib.request.urlopen
    try:
        with open_fn(request, timeout=timeout) as response:
            raw = response.read()
            status_code = getattr(response, "status", 200)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return {
                "ok": True,
                "online": True,
                "release_encontrada": False,
                "mensagem": "nenhuma release publicada ainda no GitHub",
            }
        return {
            "ok": False,
            "online": True,
            "mensagem": f"GitHub respondeu HTTP {exc.code}",
        }
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return {
            "ok": False,
            "online": False,
            "mensagem": f"não foi possível consultar o GitHub ({exc})",
        }

    if status_code == 404:
        return {
            "ok": True,
            "online": True,
            "release_encontrada": False,
            "mensagem": "nenhuma release publicada ainda no GitHub",
        }
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return {
            "ok": False,
            "online": True,
            "mensagem": "resposta do GitHub não é JSON válido",
        }
    tag = str(payload.get("tag_name") or payload.get("name") or "").strip()
    if not tag:
        return {
            "ok": True,
            "online": True,
            "release_encontrada": False,
            "mensagem": "release encontrada, mas sem tag de versão",
        }
    latest = _parse_version(tag)
    current = _parse_version(__version__)
    newer = latest > current
    return {
        "ok": True,
        "online": True,
        "release_encontrada": True,
        "versao_remota": tag.lstrip("vV"),
        "atualizacao_disponivel": newer,
        "mensagem": (
            f"há uma versão mais nova: {tag}"
            if newer
            else f"a versão instalada {__version__} já é a mais recente publicada ({tag})"
        ),
    }


def format_online_report(result: dict[str, Any]) -> str:
    prefix = "consulta online:"
    return f"{prefix} {result.get('mensagem', 'sem detalhes')}"
