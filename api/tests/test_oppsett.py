"""Oppsettet: API-et starter ikke uten nøkkelen til hash-kjeden, og feil i oppsettet lekker ikke
hemmeligheter."""

from __future__ import annotations

import os

import pytest
from pydantic import ValidationError

from app.config import Innstillinger
from app.main import lag_app
from tests.conftest import LOGG_NOKKEL

PASSORD = "hemmelig-passord-som-ikke-skal-lekke"
GRUNNOPPSETT = {
    "DATASHEET_METADATA_URL": f"postgresql+psycopg://datasheet_api:{PASSORD}@127.0.0.1:1/datasheet",
    "DATASHEET_OIDC_ISSUER": "http://localhost:8080/realms/datasheet",
    "DATASHEET_OIDC_JWKS_URL": "http://localhost:8080/realms/datasheet/protocol/openid-connect/certs",
}


@pytest.fixture
def miljo(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    # Testen skal ikke avhenge av miljøet den kjøres i: fjern alt som kan påvirke oppsettet.
    for navn in list(os.environ):
        if navn.startswith(("DATASHEET_", "DATABRICKS_")):
            monkeypatch.delenv(navn)
    for navn, verdi in GRUNNOPPSETT.items():
        monkeypatch.setenv(navn, verdi)
    return monkeypatch


def test_api_starter_ikke_uten_nokkel(miljo: pytest.MonkeyPatch) -> None:
    with pytest.raises(ValidationError) as e:
        lag_app()
    assert "logg_hmac_nokkel" in str(e.value)
    assert PASSORD not in str(e.value)


@pytest.mark.parametrize("nokkel", ["", "   ", "for-kort"])
def test_tom_eller_kort_nokkel_avvises(miljo: pytest.MonkeyPatch, nokkel: str) -> None:
    miljo.setenv("DATASHEET_LOGG_HMAC_NOKKEL", nokkel)
    with pytest.raises(ValidationError, match="minst 32 tegn") as e:
        Innstillinger()  # type: ignore[call-arg]
    assert PASSORD not in str(e.value)


def test_nokkelen_vises_ikke(miljo: pytest.MonkeyPatch) -> None:
    miljo.setenv("DATASHEET_LOGG_HMAC_NOKKEL", LOGG_NOKKEL)
    i = Innstillinger()  # type: ignore[call-arg]
    assert i.logg_nokkel == LOGG_NOKKEL.encode()
    assert LOGG_NOKKEL not in repr(i)
    assert LOGG_NOKKEL not in str(i.model_dump())
    lag_app(i)
