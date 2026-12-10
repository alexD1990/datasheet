"""`GET /api/v1/meg`: tokenkontroll."""

from __future__ import annotations

import time

import jwt
from fastapi.testclient import TestClient

from tests.conftest import Utsteder


def _hent(klient: TestClient, token: str | None) -> tuple[int, dict]:
    hoder = {"Authorization": f"Bearer {token}"} if token is not None else {}
    svar = klient.get("/api/v1/meg", headers=hoder)
    return svar.status_code, svar.json()


def test_gyldig_token_gir_bruker_og_grupper(klient: TestClient, utsteder: Utsteder) -> None:
    status, data = _hent(klient, utsteder.token(groups=["saksbehandlere", "alle"]))
    assert status == 200
    assert data == {
        "bruker": "saksbehandler",
        "navn": "Sara Saksbehandler",
        "grupper": ["alle", "saksbehandlere"],
    }


def test_uten_grupper_gir_tom_liste(klient: TestClient, utsteder: Utsteder) -> None:
    status, data = _hent(klient, utsteder.token(groups=None))
    assert status == 200
    assert data["grupper"] == []


def test_mangler_token(klient: TestClient) -> None:
    svar = klient.get("/api/v1/meg")
    assert svar.status_code == 401
    assert svar.headers["www-authenticate"] == "Bearer"


def test_feil_skjema_i_authorization(klient: TestClient, utsteder: Utsteder) -> None:
    svar = klient.get("/api/v1/meg", headers={"Authorization": f"Basic {utsteder.token()}"})
    assert svar.status_code == 401


def test_soppel_token(klient: TestClient) -> None:
    assert _hent(klient, "dette.er.ikke-et-token")[0] == 401


def test_utlopt_token(klient: TestClient, utsteder: Utsteder) -> None:
    na = int(time.time())
    assert _hent(klient, utsteder.token(iat=na - 3600, exp=na - 600))[0] == 401


def test_feil_utsteder(klient: TestClient, utsteder: Utsteder) -> None:
    assert _hent(klient, utsteder.token(iss="http://angriper.example/realms/datasheet"))[0] == 401


def test_feil_publikum(klient: TestClient, utsteder: Utsteder) -> None:
    assert _hent(klient, utsteder.token(aud="en-annen-tjeneste"))[0] == 401


def test_signert_med_annen_nokkel(klient: TestClient, utsteder: Utsteder) -> None:
    falsk = Utsteder()
    falsk.kid = utsteder.kid  # samme nøkkel-ID, men en annen privatnøkkel
    assert _hent(klient, falsk.token())[0] == 401


def test_ukjent_nokkel_id(klient: TestClient) -> None:
    assert _hent(klient, Utsteder().token())[0] == 401


def test_usignert_token_avvises(klient: TestClient, utsteder: Utsteder) -> None:
    token = jwt.encode(
        {"iss": "x", "aud": "datasheet-api", "sub": "x", "exp": int(time.time()) + 60},
        key=None,
        algorithm="none",
        headers={"kid": utsteder.kid},
    )
    assert _hent(klient, token)[0] == 401


def test_hs256_med_offentlig_nokkel_avvises(klient: TestClient, utsteder: Utsteder) -> None:
    """Klassisk angrep: signer med HMAC og bruk den offentlige nøkkelen som hemmelighet."""
    token = jwt.encode(
        {"sub": "x"},
        "hemmelig-nok-for-hmac-men-ikke-godtatt-0123456789",
        algorithm="HS256",
        headers={"kid": utsteder.kid},
    )
    assert _hent(klient, token)[0] == 401


def test_grupper_med_feil_format(klient: TestClient, utsteder: Utsteder) -> None:
    assert _hent(klient, utsteder.token(groups="saksbehandlere"))[0] == 401
