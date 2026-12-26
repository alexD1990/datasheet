"""Admin-web serveres av API-et under /admin/ (B5), fra mappen bygget i API-bildet.

- `/admin/oppsett.json` lages fra innstillingene, som for addin-web: påloggingen og API-adressen.
  Adressen er den nettleseren brukte (samme opphav), så admin-web aldri kaller noe annet.
- Alle svar under /admin/ får en streng CSP: bare egne filer, og kall bare til API-et og
  identitetsleverandøren. Ingen CDN, ingen eksterne skrifter.
- `style-src 'unsafe-inline'` trengs fordi CodeMirror legger inn stilene sine som `<style>`.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response

from .config import Innstillinger

ENTRA_OPPHAV = "https://login.microsoftonline.com"


def _opphav(url: str) -> str:
    d = urlsplit(url)
    return f"{d.scheme}://{d.netloc}" if d.scheme and d.netloc else ""


def utsteder(i: Innstillinger) -> str:
    return (i.admin_oidc_utsteder or i.oidc_issuer).rstrip("/")


def csp(i: Innstillinger) -> str:
    if i.admin_palogging == "demo":
        return (
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
            "connect-src 'self'; frame-src 'none'; form-action 'self'; base-uri 'none'; "
            "object-src 'none'; frame-ancestors 'none'"
        )
    idp = (
        _opphav(i.admin_entra_autoritet or ENTRA_OPPHAV)
        if i.admin_palogging == "entra"
        else _opphav(utsteder(i))
    )
    return (
        "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
        f"connect-src 'self' {idp}; frame-src {idp}; form-action 'self' {idp}; base-uri 'none'; "
        "object-src 'none'; frame-ancestors 'none'"
    ).replace("  ", " ")


def oppsett(i: Innstillinger, api: str) -> dict[str, Any]:
    if i.admin_palogging == "demo":
        return {"api": api, "palogging": "demo"}
    if i.admin_palogging == "entra":
        return {
            "api": api,
            "palogging": "entra",
            "entra": {
                "klientId": i.admin_entra_klient_id,
                "autoritet": i.admin_entra_autoritet,
                "apiScope": i.admin_entra_api_scope,
            },
        }
    return {
        "api": api,
        "palogging": "keycloak",
        "keycloak": {
            "utsteder": utsteder(i),
            "klientId": i.admin_oidc_klient_id,
            "scope": i.admin_oidc_scope,
        },
    }


class _Sikkerhetshoder(BaseHTTPMiddleware):
    def __init__(self, app: Any, policy: str) -> None:
        super().__init__(app)
        self._policy = policy

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        svar = await call_next(request)
        if request.url.path == "/admin" or request.url.path.startswith("/admin/"):
            svar.headers["Content-Security-Policy"] = self._policy
            svar.headers["X-Content-Type-Options"] = "nosniff"
            svar.headers["Referrer-Policy"] = "no-referrer"
            if not request.url.path.startswith("/admin/assets/"):
                svar.headers["Cache-Control"] = "no-cache"
        return svar


def monter(app: FastAPI, i: Innstillinger) -> None:
    """Serverer admin-web hvis mappen er satt. Uten mappe (utvikling, tester) finnes ikke /admin."""
    if i.admin_mappe is None:
        return
    if not (i.admin_mappe / "index.html").is_file():
        raise RuntimeError(f"DATASHEET_ADMIN_MAPPE={i.admin_mappe} har ingen index.html")

    @app.get("/admin", include_in_schema=False)
    def til_admin() -> RedirectResponse:
        return RedirectResponse("/admin/", status_code=308)

    @app.get("/admin/oppsett.json", include_in_schema=False)
    def admin_oppsett(request: Request) -> JSONResponse:
        api = str(request.base_url).rstrip("/")
        return JSONResponse(oppsett(i, api), headers={"Cache-Control": "no-store"})

    app.mount("/admin", StaticFiles(directory=i.admin_mappe, html=True), name="admin")
    app.add_middleware(_Sikkerhetshoder, policy=csp(i))
