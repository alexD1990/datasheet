"""CORS for addin-web: bare opphavene i oppsettet, ingen jokertegn."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.main import lag_app
from tests.conftest import DOD_DATABASE, lag_innstillinger

TILLEGG = "https://addin.kunde.no"


@pytest.fixture
def klient(jwks_fil: Path) -> Iterator[TestClient]:
    i = lag_innstillinger(DOD_DATABASE, jwks_fil).model_copy(
        update={"cors_opphav": f"{TILLEGG}, http://localhost:3000"}
    )
    with TestClient(lag_app(i)) as k:
        yield k


def _forhandssjekk(klient: TestClient, opphav: str, metode: str = "POST") -> dict[str, str]:
    r = klient.options(
        "/api/v1/kjor/1",
        headers={
            "Origin": opphav,
            "Access-Control-Request-Method": metode,
            "Access-Control-Request-Headers": "authorization, content-type",
        },
    )
    return {k.lower(): v for k, v in r.headers.items()} | {"status": str(r.status_code)}


@pytest.mark.parametrize("opphav", [TILLEGG, "http://localhost:3000"])
def test_tillatt_opphav(klient: TestClient, opphav: str) -> None:
    h = _forhandssjekk(klient, opphav)
    assert h["status"] == "200"
    assert h["access-control-allow-origin"] == opphav
    assert "access-control-allow-credentials" not in h
    assert "authorization" in h["access-control-allow-headers"].lower()
    r = klient.get("/api/v1/meg", headers={"Origin": opphav})
    assert r.headers["access-control-allow-origin"] == opphav


@pytest.mark.parametrize(
    "opphav", ["https://ondsinnet.no", "https://addin.kunde.no.ondsinnet.no", "http://addin.kunde.no", "null"]
)
def test_andre_opphav_avvises(klient: TestClient, opphav: str) -> None:
    h = _forhandssjekk(klient, opphav)
    assert h["status"] == "400"
    assert "access-control-allow-origin" not in h
    r = klient.get("/api/v1/meg", headers={"Origin": opphav})
    assert "access-control-allow-origin" not in {k.lower() for k in r.headers}


def test_andre_metoder_avvises(klient: TestClient) -> None:
    assert _forhandssjekk(klient, TILLEGG, "DELETE")["status"] == "400"


def test_uten_oppsett_ingen_cors(jwks_fil: Path) -> None:
    with TestClient(lag_app(lag_innstillinger(DOD_DATABASE, jwks_fil))) as k:
        r = k.get("/api/v1/meg", headers={"Origin": TILLEGG})
    assert "access-control-allow-origin" not in {h.lower() for h in r.headers}


@pytest.mark.parametrize(
    "verdi",
    ["*", "https://*.kunde.no", "https://addin.kunde.no/", "https://addin.kunde.no/sti", "addin.kunde.no"],
)
def test_jokertegn_og_stier_avvises_i_oppsettet(jwks_fil: Path, verdi: str) -> None:
    with pytest.raises(ValidationError, match="gyldig opphav"):
        lag_innstillinger(DOD_DATABASE, jwks_fil).model_validate(
            {**lag_innstillinger(DOD_DATABASE, jwks_fil).model_dump(), "cors_opphav": verdi}
        )
