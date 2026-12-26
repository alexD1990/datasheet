"""Serverer demo-landingssiden (`/demo/`) og nettleser-regnearket (`/demo/ark/`) kun i demo-modus (D6).

Når `DATASHEET_DEMO_MODUS` er False (produksjon), monteres ingen demo-ruter.
"""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from .config import Innstillinger


def monter(app: FastAPI, i: Innstillinger) -> None:
    if not i.demo_modus or i.demo_mappe is None:
        return
    landing = i.demo_mappe / "landing"
    ark = i.demo_mappe / "ark"
    if not (landing / "index.html").is_file():
        return

    @app.get("/", include_in_schema=False)
    def rot_til_demo() -> RedirectResponse:
        return RedirectResponse("/demo/")

    @app.get("/demo", include_in_schema=False)
    def demo_uten_skrastrek() -> RedirectResponse:
        return RedirectResponse("/demo/")

    if (ark / "nettleser.html").is_file():

        @app.get("/demo/ark/oppsett.json", include_in_schema=False)
        def ark_oppsett(request: Request) -> JSONResponse:
            api = str(request.base_url).rstrip("/")
            return JSONResponse({"api": api, "palogging": "demo", "maksNoklerPerKall": i.maks_nokler})

        app.mount("/demo/ark", StaticFiles(directory=str(ark), html=True), name="demo-ark")

    app.mount("/demo", StaticFiles(directory=str(landing), html=True), name="demo-landing")
