#!/usr/bin/env python3
"""Smoke-check the installed package UI server from outside the source tree."""

from __future__ import annotations

import json
import threading
import urllib.request

from irpf_local.web_server import make_server


def main() -> int:
    server = make_server("127.0.0.1", 0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address[:2]
    base = f"http://{host}:{port}"
    try:
        with urllib.request.urlopen(base + "/api/health", timeout=10) as response:
            health = json.loads(response.read().decode("utf-8"))
        if not health.get("ok") or health.get("versao") != "0.6.0":
            raise SystemExit(f"health check failed: {health}")
        with urllib.request.urlopen(base + "/", timeout=10) as response:
            html = response.read().decode("utf-8")
            csp = response.headers.get("Content-Security-Policy", "")
        if "Caderno Fiscal" not in html or "default-src 'self'" not in csp:
            raise SystemExit("index page or CSP missing")
        request = urllib.request.Request(
            base + "/api/simular-2026",
            data=json.dumps({"renda_mensal": "6500.00"}).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "X-IRPF-Token": server.token,
            },
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=10) as response:
            payload = json.loads(response.read().decode("utf-8"))
        if payload["totais"]["imposto_mensal_devido"] != "598.61":
            raise SystemExit(f"unexpected simulation: {payload['totais']}")
        print(f"ui smoke ok on {base}")
        return 0
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


if __name__ == "__main__":
    raise SystemExit(main())
