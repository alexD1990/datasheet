"""`GET /api/v1/helse`."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.main import lag_app
from tests.conftest import lag_innstillinger


def test_helse_svarer_naar_metadatabasen_svarer(metadata_url: str, jwks_fil: Path) -> None:
    with TestClient(lag_app(lag_innstillinger(metadata_url, jwks_fil))) as k:
        svar = k.get("/api/v1/helse")
    assert svar.status_code == 200
    assert svar.json() == {"status": "ok", "metadatabase": "ok"}


def test_helse_gir_503_naar_metadatabasen_ikke_svarer(klient: TestClient) -> None:
    svar = klient.get("/api/v1/helse")
    assert svar.status_code == 503
    assert svar.json()["status"] == "feil"


def test_ingen_ruter_utenfor_api_v1(klient: TestClient) -> None:
    stier = list(klient.get("/api/v1/openapi.json").json()["paths"])
    assert stier and all(s.startswith("/api/v1/") for s in stier)


def test_swagger_ui_er_slaatt_av(klient: TestClient) -> None:
    """Swagger UI henter JavaScript fra CDN; ingenting skal hente eksterne ressurser."""
    assert klient.get("/docs").status_code == 404
    assert klient.get("/redoc").status_code == 404
