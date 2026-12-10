"""Roller i admin og styring: fra oppsettet, i /meg, og 403 uten rolle."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.config import Innstillinger
from app.main import lag_app
from tests.conftest import DOD_DATABASE, LOGG_NOKKEL, PUBLIKUM, UTSTEDER, Utsteder


@pytest.fixture
def rolleklient(jwks_fil: Path) -> Iterator[TestClient]:
    i = Innstillinger(
        metadata_url=DOD_DATABASE,
        oidc_issuer=UTSTEDER,
        oidc_audience=PUBLIKUM,
        oidc_jwks_fil=jwks_fil,
        logg_hmac_nokkel=LOGG_NOKKEL,
        analytiker_grupper="analytikere",
        dataansvarlig_grupper="dataansvarlige, 0f1e2d3c-4b5a-6978-8796-a5b4c3d2e1f0",
        styring_grupper="dataansvarlige,revisjon",
    )
    with TestClient(lag_app(i)) as k:
        yield k


def _meg(k: TestClient, utsteder: Utsteder, grupper: list[str]) -> list[str]:
    svar = k.get("/api/v1/meg", headers={"Authorization": f"Bearer {utsteder.token(groups=grupper)}"})
    assert svar.status_code == 200
    return svar.json()["roller"]


def test_roller_fra_gruppene(rolleklient: TestClient, utsteder: Utsteder) -> None:
    assert _meg(rolleklient, utsteder, ["saksbehandlere"]) == []
    assert _meg(rolleklient, utsteder, ["analytikere"]) == ["analytiker"]
    assert _meg(rolleklient, utsteder, ["dataansvarlige"]) == ["dataansvarlig", "styring"]
    # Entra: objekt-ID-er, ikke navn.
    assert _meg(rolleklient, utsteder, ["0f1e2d3c-4b5a-6978-8796-a5b4c3d2e1f0"]) == ["dataansvarlig"]
    assert _meg(rolleklient, utsteder, ["revisjon", "analytikere"]) == ["analytiker", "styring"]


@pytest.mark.parametrize(
    ("metode", "sti"),
    [
        ("GET", "/api/v1/styring/logg/verifiser"),
        ("GET", "/api/v1/styring/logg"),
        ("GET", "/api/v1/styring/logg.csv"),
        ("GET", "/api/v1/styring/statistikk"),
        ("GET", "/api/v1/styring/avvik"),
        ("GET", "/api/v1/styring/styringslogg"),
        ("GET", "/api/v1/styring/overvakede-nokler"),
        ("POST", "/api/v1/styring/avvik/1/behandlet"),
        ("GET", "/api/v1/admin/sporringer"),
        ("GET", "/api/v1/admin/koblinger"),
        ("POST", "/api/v1/admin/sporringer"),
        ("POST", "/api/v1/admin/versjoner/1/godkjenn"),
        ("POST", "/api/v1/admin/versjoner/1/test"),
        ("PUT", "/api/v1/admin/sporringer/1/tilganger"),
    ],
)
def test_saksbehandler_naar_ikke_admin_og_styring(
    rolleklient: TestClient, utsteder: Utsteder, metode: str, sti: str
) -> None:
    """Rollen sjekkes før noe annet, også før databasen og før innholdet i forespørselen."""
    token = utsteder.token(groups=["saksbehandlere"])
    svar = rolleklient.request(metode, sti, headers={"Authorization": f"Bearer {token}"}, json={})
    assert svar.status_code == 403, (sti, svar.text)
    assert "krever rollen" in svar.json()["detail"]


def test_uten_token_401(rolleklient: TestClient) -> None:
    assert rolleklient.get("/api/v1/admin/sporringer").status_code == 401


@pytest.mark.parametrize(
    ("felt", "verdi"),
    [
        ("arbeidstid", "17:00-07:00"),
        ("arbeidstid", "hele dagen"),
        ("arbeidsdager", "0-5"),
        ("tidssone", "Oslo/Norge"),
    ],
)
def test_ugyldig_oppsett_for_avvik(felt: str, verdi: str) -> None:
    with pytest.raises(ValidationError):
        Innstillinger(
            metadata_url=DOD_DATABASE,
            oidc_issuer=UTSTEDER,
            oidc_jwks_fil="x",
            logg_hmac_nokkel=LOGG_NOKKEL,
            **{felt: verdi},
        )


def test_arbeidstid_tolkes() -> None:
    i = Innstillinger(
        metadata_url=DOD_DATABASE,
        oidc_issuer=UTSTEDER,
        oidc_jwks_fil="x",
        logg_hmac_nokkel=LOGG_NOKKEL,
        arbeidstid="7:30-16:00",
        arbeidsdager="1-4,6",
    )
    assert [str(t) for t in i.arbeidstid_fra_til] == ["07:30:00", "16:00:00"]
    assert i.arbeidsdager_sett == {1, 2, 3, 4, 6}
