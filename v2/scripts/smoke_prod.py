from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass

import httpx


@dataclass(slots=True)
class SmokeCheckResult:
    """Resultado individual de una verificación post-despliegue en vivo."""

    name: str
    ok: bool
    status_code: int | None
    detail: str


def _safe_request(
    client: httpx.Client,
    method: str,
    url: str,
    **kwargs: object,
) -> tuple[httpx.Response | None, str | None]:
    try:
        resp = client.request(method, url, **kwargs)
        return resp, None
    except httpx.HTTPError as exc:
        return None, str(exc)


def run_smoke_checks(
    api_url: str,
    web_url: str,
    *,
    client: httpx.Client | None = None,
    timeout: float = 15.0,
) -> list[SmokeCheckResult]:
    """Ejecuta las 7 pruebas de humo sobre API v2 (Railway) y Web v2 (Cloudflare Pages)."""
    api_base = (api_url or "").strip().rstrip("/")
    web_base = (web_url or "").strip().rstrip("/")
    if not api_base or not web_base:
        raise ValueError("api_url y web_url son obligatorios para smoke_prod.")

    owns_client = client is None
    http_client = client or httpx.Client(timeout=timeout, follow_redirects=True)
    results: list[SmokeCheckResult] = []

    try:
        # 1. GET /health == 200
        resp, err = _safe_request(http_client, "GET", f"{api_base}/health")
        if err or resp is None:
            results.append(SmokeCheckResult("api_health", False, None, f"Error HTTP: {err}"))
        else:
            is_ok = resp.status_code == 200
            if is_ok:
                try:
                    is_ok = resp.json().get("status") == "ok"
                except ValueError:
                    is_ok = False
            results.append(
                SmokeCheckResult(
                    "api_health",
                    is_ok,
                    resp.status_code,
                    "status=ok" if is_ok else f"Respuesta inesperada: {resp.text[:160]}",
                )
            )

        # 2. POST /api/v2/intake/presign sin token == 401
        resp, err = _safe_request(
            http_client,
            "POST",
            f"{api_base}/api/v2/intake/presign",
            json={"asset_type": "BUSINESS_CARD", "content_type": "image/jpeg", "size_bytes": 1024},
        )
        if err or resp is None:
            results.append(
                SmokeCheckResult("api_presign_unauthorized", False, None, f"Error HTTP: {err}")
            )
        else:
            is_ok = resp.status_code == 401
            results.append(
                SmokeCheckResult(
                    "api_presign_unauthorized",
                    is_ok,
                    resp.status_code,
                    "Zero-Trust 401 verificado" if is_ok else f"Esperaba 401, recibió {resp.status_code}",
                )
            )

        # 3. Preflight OPTIONS CORS desde web_url devuelve Access-Control-Allow-Origin exacto
        resp, err = _safe_request(
            http_client,
            "OPTIONS",
            f"{api_base}/api/v2/intake/presign",
            headers={
                "Origin": web_base,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "authorization,content-type",
            },
        )
        if err or resp is None:
            results.append(SmokeCheckResult("api_cors_preflight", False, None, f"Error HTTP: {err}"))
        else:
            acao = (resp.headers.get("access-control-allow-origin") or "").strip().rstrip("/")
            is_ok = resp.status_code in (200, 204) and acao == web_base and acao != "*"
            results.append(
                SmokeCheckResult(
                    "api_cors_preflight",
                    is_ok,
                    resp.status_code,
                    (
                        f"Allow-Origin={acao}"
                        if is_ok
                        else f"Allow-Origin={acao!r} (esperado {web_base!r})"
                    ),
                )
            )

        # 4. GET /api/v2/cards/__smoke-nonexistent__ == 404 limpio
        resp, err = _safe_request(
            http_client, "GET", f"{api_base}/api/v2/cards/__smoke-nonexistent__"
        )
        if err or resp is None:
            results.append(SmokeCheckResult("api_card_not_found", False, None, f"Error HTTP: {err}"))
        else:
            is_ok = resp.status_code == 404
            results.append(
                SmokeCheckResult(
                    "api_card_not_found",
                    is_ok,
                    resp.status_code,
                    "404 limpio confirmado" if is_ok else f"Esperaba 404, recibió {resp.status_code}",
                )
            )

        # 5-7. Rutas estáticas en Cloudflare Pages (/login/, /upload/, /cms/) == 200
        for check_name, path in (
            ("web_login_route", "/login/"),
            ("web_upload_route", "/upload/"),
            ("web_cms_route", "/cms/"),
        ):
            resp, err = _safe_request(http_client, "GET", f"{web_base}{path}")
            if err or resp is None:
                results.append(SmokeCheckResult(check_name, False, None, f"Error HTTP: {err}"))
            else:
                is_ok = resp.status_code == 200
                results.append(
                    SmokeCheckResult(
                        check_name,
                        is_ok,
                        resp.status_code,
                        f"{path} -> {resp.status_code}",
                    )
                )
    finally:
        if owns_client:
            http_client.close()

    return results


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Validador post-despliegue de API v2 (Railway) y Web v2 (Cloudflare Pages)."
    )
    parser.add_argument("--api-url", required=True, help="URL pública HTTPS del API v2.")
    parser.add_argument("--web-url", required=True, help="URL pública HTTPS del frontend Web v2.")
    parser.add_argument("--timeout", type=float, default=15.0, help="Timeout por petición (s).")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    try:
        checks = run_smoke_checks(args.api_url, args.web_url, timeout=args.timeout)
    except (ValueError, httpx.HTTPError) as exc:
        print(f"[smoke_prod] ERROR: {exc}", file=sys.stderr)
        return 1

    print("| Check | Estado | HTTP | Detalle |")
    print("| :--- | :--- | :--- | :--- |")
    for item in checks:
        state = "PASS" if item.ok else "FAIL"
        code = str(item.status_code) if item.status_code is not None else "-"
        print(f"| {item.name} | {state} | {code} | {item.detail} |")

    return 0 if all(item.ok for item in checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
