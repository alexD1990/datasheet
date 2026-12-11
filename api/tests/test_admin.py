"""Admin: utkast, testkjøring, godkjenningsflyt og tilganger gjennom API-et (fase 3).

Mot en nymigrert metadatabase med API-ets egen databasebruker og demo-varehuset, som i drift.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import IntegrityError

from app import katalog, logg
from app.admin import _feil
from app.main import lag_app
from tests.conftest import LOGG_NOKKEL, Utsteder, lag_innstillinger, migrer_paa_nytt

KOBLING_REF = "DATASHEET_KOBLING_ADMINTEST"
A = "/api/v1/admin"


@pytest.fixture(scope="module")
def eier(metadata_url: str, varehus_url: str) -> Iterator[Engine]:
    migrer_paa_nytt(metadata_url)
    gammel = os.environ.get(KOBLING_REF)
    os.environ[KOBLING_REF] = varehus_url
    e = create_engine(metadata_url)
    with e.begin() as conn:
        katalog.opprett_kobling(conn, "varehus", "postgres", KOBLING_REF)
    yield e
    e.dispose()
    if gammel is None:
        os.environ.pop(KOBLING_REF, None)
    else:
        os.environ[KOBLING_REF] = gammel


@pytest.fixture(scope="module")
def kobling(eier: Engine) -> int:
    with eier.connect() as conn:
        return conn.execute(text("SELECT id FROM kobling WHERE navn = 'varehus'")).scalar_one()


@pytest.fixture
def api(api_db_url: str, jwks_fil: Path, eier: Engine) -> Iterator[TestClient]:
    i = lag_innstillinger(api_db_url, jwks_fil).model_copy(
        update={
            "tillatte_dataklasser": "intern,personopplysninger",
            "analytiker_grupper": "analytikere",
            "dataansvarlig_grupper": "dataansvarlige",
            "styring_grupper": "dataansvarlige",
            "test_maks_rader": 5,
            "maks_nokler": 50,
        }
    )
    with TestClient(lag_app(i)) as k:
        yield k


def _hode(utsteder: Utsteder, sub: str, navn: str, *grupper: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {utsteder.token(sub=sub, preferred_username=navn, groups=list(grupper))}"
    }


@pytest.fixture
def an(utsteder: Utsteder) -> dict[str, str]:
    return _hode(utsteder, "id-analytiker", "analytiker", "analytikere")


@pytest.fixture
def da(utsteder: Utsteder) -> dict[str, str]:
    return _hode(utsteder, "id-dataansvarlig", "dataansvarlig", "dataansvarlige")


@pytest.fixture
def sb(utsteder: Utsteder) -> dict[str, str]:
    return _hode(utsteder, "id-saksbehandler", "saksbehandler", "saksbehandlere")


def _fnr(varehus_url: str, n: int) -> list[str]:
    e = create_engine(varehus_url)
    try:
        with e.connect() as conn:
            return list(
                conn.execute(
                    text("SELECT fnr FROM datasheet.person ORDER BY fnr LIMIT :n"), {"n": n}
                ).scalars()
            )
    finally:
        e.dispose()


BERIK_SQL = (
    "SELECT p.fnr AS nokkel, p.fornavn, p.etternavn FROM datasheet.person p WHERE p.fnr = ANY(:nokler)"
)


def _ny(api: TestClient, hode: dict[str, str], kobling: int, navn: str, **endring: Any) -> dict[str, Any]:
    inn: dict[str, Any] = {
        "navn": navn,
        "beskrivelse": "Fornavn og etternavn",
        "domene": "Person",
        "sql": BERIK_SQL,
        "kobling_id": kobling,
        "dataklasse": "personopplysninger",
        "inn_nokkeltype": "fnr",
        "parametere": [],
        **endring,
    }
    r = api.post(f"{A}/sporringer", json=inn, headers=hode)
    assert r.status_code == 201, r.text
    return r.json()


def _status(api: TestClient, hode: dict[str, str], sporring_id: int) -> dict[str, str]:
    s = api.get(f"{A}/sporringer/{sporring_id}", headers=hode).json()
    return {str(v["versjon"]): v["status"] for v in s["versjoner"]}


# --- utkast ---


def test_utkast_kontrolleres_som_i_fase_1(api: TestClient, an: dict[str, str], kobling: int) -> None:
    for endring, melding in [
        ({"sql": "DELETE FROM datasheet.person"}, "SQL-en besto ikke kontrollen"),
        ({"sql": "SELECT 1 AS x; SELECT 2 AS y"}, "SQL-en besto ikke kontrollen"),
        (
            {"sql": "SELECT fnr FROM datasheet.person WHERE fnr = :fnr", "inn_nokkeltype": None},
            "ikke erklært",
        ),
        ({"inn_nokkeltype": None}, "bare brukes i en berikelse"),
        (
            {"parametere": [{"navn": "år", "type": "tall"}], "sql": "SELECT 1 AS x", "inn_nokkeltype": None},
            "Parameternavnet",
        ),
        ({"parametere": [{"navn": "x", "type": "bilde"}]}, "ukjent type"),
        ({"kobling_id": 9999}, "finnes ikke"),
    ]:
        r = api.post(
            f"{A}/sporringer",
            json={
                "navn": "feil",
                "sql": BERIK_SQL,
                "kobling_id": kobling,
                "dataklasse": "intern",
                "inn_nokkeltype": "fnr",
                **endring,
            },
            headers=an,
        )
        assert r.status_code in (400, 409), (endring, r.text)
        assert melding in r.json()["detail"], (endring, r.json())
    r = api.post(
        f"{A}/sporringer",
        json={
            "navn": "x",
            "sql": BERIK_SQL,
            "kobling_id": kobling,
            "dataklasse": "intern",
            "inn_nokkeltype": "pnr",
        },
        headers=an,
    )
    assert r.status_code == 422


def test_opprett_endre_og_navn_er_unikt(api: TestClient, an: dict[str, str], kobling: int) -> None:
    ny = _ny(api, an, kobling, "Navn fra fnr")
    assert api.post(
        f"{A}/sporringer",
        json={
            "navn": "Navn fra fnr",
            "sql": BERIK_SQL,
            "kobling_id": kobling,
            "dataklasse": "intern",
            "inn_nokkeltype": "fnr",
        },
        headers=an,
    ).json() == {"detail": "Det finnes allerede en spørring med dette navnet"}
    r = api.put(
        f"{A}/versjoner/{ny['versjon_id']}",
        json={
            "sql": "SELECT p.fnr AS nokkel, p.fornavn FROM datasheet.person p WHERE p.fnr = ANY(:nokler) AND p.fornavn <> :unntatt",
            "kobling_id": kobling,
            "dataklasse": "personopplysninger",
            "inn_nokkeltype": "fnr",
            "parametere": [{"navn": "unntatt", "type": "tekst", "pakrevd": False}],
        },
        headers=an,
    )
    assert r.status_code == 200, r.text
    v = r.json()["versjoner"][0]
    assert v["status"] == "utkast" and "fornavn <> :unntatt" in v["sql"]
    assert [p["navn"] for p in v["parametere"]] == ["unntatt"]
    assert r.json()["eier"] == "id-analytiker"


def test_testkjoring_er_logget_merket_og_advarer_ved_flere_rader(
    api: TestClient, an: dict[str, str], sb: dict[str, str], kobling: int, eier: Engine, varehus_url: str
) -> None:
    fnr = _fnr(varehus_url, 2)
    dobbel = BERIK_SQL + " UNION ALL " + BERIK_SQL
    ny = _ny(api, an, kobling, "Dobbel", sql=dobbel)
    r = api.post(f"{A}/versjoner/{ny['versjon_id']}/test", json={"nokler": [*fnr, "123"]}, headers=an)
    assert r.status_code == 200, r.text
    svar = r.json()
    assert svar["antall_rader"] == 4
    assert svar["ugyldige_nokler"] == [{"verdi": "123", "grunn": "må ha 11 sifre"}]
    assert any("2 nøkler gir flere rader" in a and "B19" in a for a in svar["advarsler"]), svar["advarsler"]
    with eier.connect() as conn:
        rad = conn.execute(text("SELECT * FROM kjoring ORDER BY id DESC LIMIT 1")).mappings().one()
    assert (rad["test"], rad["status"], rad["versjon_id"], rad["formaal"], rad["hash_versjon"]) == (
        True,
        "ok",
        ny["versjon_id"],
        "Testkjøring i admin-web",
        3,
    )
    assert logg.verifiser(eier, LOGG_NOKKEL.encode()).ok
    # Lav radgrense: avkortet ved test_maks_rader (5).
    r = api.post(f"{A}/versjoner/{ny['versjon_id']}/test", json={"nokler": _fnr(varehus_url, 4)}, headers=an)
    assert r.json()["avkortet"] is True and r.json()["antall_rader"] == 5
    assert any("avkortet ved 5 rader" in a for a in r.json()["advarsler"])
    # Saksbehandleren kan ikke testkjøre, og et utkast kan ikke kjøres gjennom /berik.
    assert (
        api.post(f"{A}/versjoner/{ny['versjon_id']}/test", json={"nokler": fnr}, headers=sb).status_code
        == 403
    )
    assert api.post(f"/api/v1/berik/{ny['sporring_id']}", json={"nokler": fnr}, headers=sb).status_code == 404


def test_testkjoring_av_sql_som_feiler_kontrollen_logges_som_avvist(
    api: TestClient, an: dict[str, str], kobling: int, eier: Engine
) -> None:
    ny = _ny(api, an, kobling, "Uten nøkler", sql="SELECT 1 AS x", inn_nokkeltype=None)
    r = api.post(f"{A}/versjoner/{ny['versjon_id']}/test", json={"nokler": ["1"]}, headers=an)
    assert r.status_code == 400 and "ikke en berikelse" in r.json()["detail"]
    assert r.json()["kjoring_id"]
    with eier.connect() as conn:
        assert conn.execute(text("SELECT test, status FROM kjoring ORDER BY id DESC LIMIT 1")).one() == (
            True,
            "avvist",
        )


# --- godkjenningsflyt ---


def test_hele_godkjenningsflyten(
    api: TestClient,
    an: dict[str, str],
    da: dict[str, str],
    sb: dict[str, str],
    kobling: int,
    varehus_url: str,
) -> None:
    ny = _ny(api, an, kobling, "Personer til sak")
    s, v = ny["sporring_id"], ny["versjon_id"]
    forslag = [{"ad_gruppe": "saksbehandlere", "visningsnavn": "Saksbehandlere i kontroll"}]
    r = api.post(
        f"{A}/versjoner/{v}/send", json={"kommentar": "Til sak 12", "foreslatte_grupper": forslag}, headers=an
    )
    assert r.status_code == 200, r.text
    assert r.json()["hendelser"][0] | {"tid": None} == {
        "versjon_id": v,
        "hendelse": "sendt",
        "bruker_id": "id-analytiker",
        "bruker": "analytiker",
        "begrunnelse": "Til sak 12",
        "foreslatte_grupper": forslag,
        "tid": None,
    }

    # Låst mens den er til godkjenning.
    r = api.put(
        f"{A}/versjoner/{v}",
        json={"sql": BERIK_SQL, "kobling_id": kobling, "dataklasse": "intern", "inn_nokkeltype": "fnr"},
        headers=an,
    )
    assert r.status_code == 409 and "til godkjenning og kan ikke endres" in r.json()["detail"]
    # Analytikeren kan ikke godkjenne (rolle), og dataansvarlig må begrunne en avvisning.
    assert api.post(f"{A}/versjoner/{v}/godkjenn", json={}, headers=an).status_code == 403
    assert api.post(f"{A}/versjoner/{v}/avvis", json={"begrunnelse": "  "}, headers=da).status_code == 422

    r = api.post(f"{A}/versjoner/{v}/avvis", json={"begrunnelse": "Mangler fødselsdato"}, headers=da)
    assert r.status_code == 200
    assert _status(api, da, s) == {"1": "utkast"}
    assert r.json()["hendelser"][0]["begrunnelse"] == "Mangler fødselsdato"

    # Sendt på nytt og trukket tilbake av analytikeren.
    assert api.post(f"{A}/versjoner/{v}/send", json={}, headers=an).status_code == 200
    assert api.post(f"{A}/versjoner/{v}/trekk-tilbake", json={}, headers=an).status_code == 200
    assert _status(api, da, s) == {"1": "utkast"}
    # Godkjenning av et utkast som ikke er sendt.
    r = api.post(f"{A}/versjoner/{v}/godkjenn", json={}, headers=da)
    assert r.status_code == 409 and r.json()["detail"] == "Versjonen er utkast, ikke til godkjenning"

    assert (
        api.post(f"{A}/versjoner/{v}/send", json={"foreslatte_grupper": forslag}, headers=an).status_code
        == 200
    )
    r = api.post(f"{A}/versjoner/{v}/godkjenn", json={"kommentar": "OK"}, headers=da)
    assert r.status_code == 200, r.text
    assert r.json()["versjoner"][0]["godkjent_av"] == "id-dataansvarlig"
    assert [h["hendelse"] for h in r.json()["hendelser"]] == [
        "godkjent",
        "sendt",
        "trukket_tilbake",
        "sendt",
        "avvist",
        "sendt",
    ]

    # Publisert, men ingen tilgang ennå.
    fnr = _fnr(varehus_url, 1)
    assert (
        api.post(f"/api/v1/berik/{s}", json={"nokler": fnr, "formaal": "sak"}, headers=sb).status_code == 403
    )
    r = api.put(
        f"{A}/sporringer/{s}/tilganger",
        json={**forslag[0], "krever_formaal": True, "maks_rader": 50},
        headers=da,
    )
    assert r.status_code == 200
    assert r.json()["tilganger"] == [
        {
            "ad_gruppe": "saksbehandlere",
            "visningsnavn": "Saksbehandlere i kontroll",
            "krever_formaal": True,
            "maks_rader": 50,
        }
    ]
    assert api.put(f"{A}/sporringer/{s}/tilganger", json=forslag[0], headers=an).status_code == 403
    r = api.post(f"/api/v1/berik/{s}", json={"nokler": fnr, "formaal": "sak"}, headers=sb)
    assert r.status_code == 200 and r.json()["antall_rader"] == 1

    # Ny versjon fra den publiserte; bare ett åpent utkast om gangen.
    r = api.post(f"{A}/versjoner/{v}/ny-versjon", headers=an)
    assert r.status_code == 201
    r2 = api.post(f"{A}/versjoner/{v}/ny-versjon", headers=an)
    assert r2.status_code == 409 and "allerede versjon 2 som utkast" in r2.json()["detail"]
    assert _status(api, da, s) == {"2": "utkast", "1": "publisert"}
    # Den publiserte er låst.
    r = api.put(
        f"{A}/versjoner/{v}",
        json={"sql": BERIK_SQL, "kobling_id": kobling, "dataklasse": "intern", "inn_nokkeltype": "fnr"},
        headers=an,
    )
    assert r.status_code == 409

    # Trukket: saksbehandleren ser den ikke lenger.
    assert (
        api.post(f"{A}/versjoner/{v}/trekk", json={"begrunnelse": "Feil i data"}, headers=da).status_code
        == 200
    )
    assert (
        api.post(f"/api/v1/berik/{s}", json={"nokler": fnr, "formaal": "sak"}, headers=sb).status_code == 404
    )
    assert api.delete(f"{A}/sporringer/{s}/tilganger/saksbehandlere", headers=da).status_code == 200
    assert api.delete(f"{A}/sporringer/{s}/tilganger/saksbehandlere", headers=da).status_code == 404


def test_analytiker_kan_ikke_godkjenne_sin_egen_versjon(
    api: TestClient, utsteder: Utsteder, kobling: int
) -> None:
    """En som har begge rollene, kan godkjenne andres versjoner, men ikke sine egne."""
    begge = _hode(utsteder, "id-begge", "begge", "analytikere", "dataansvarlige")
    ny = _ny(api, begge, kobling, "Egen versjon")
    assert api.post(f"{A}/versjoner/{ny['versjon_id']}/send", json={}, headers=begge).status_code == 200
    r = api.post(f"{A}/versjoner/{ny['versjon_id']}/godkjenn", json={}, headers=begge)
    assert r.status_code == 403
    assert r.json()["detail"] == "Du kan ikke godkjenne en versjon du har laget selv (fireøyneprinsippet)"


def test_databasens_avvisning_gir_norsk_melding() -> None:
    """Fireøyneprinsippet håndheves også av databasen (B9). Kommer API-sjekken for sent, oversettes
    databasefeilen."""
    feil = IntegrityError(
        "UPDATE", {}, Exception('new row violates check constraint "ikke_egen_godkjenning"')
    )
    h = _feil(feil)
    assert (h.status_code, h.detail) == (
        403,
        "Du kan ikke godkjenne en versjon du har laget selv (fireøyneprinsippet)",
    )


def test_utkast_kan_slettes_bare_for_det_er_brukt(
    api: TestClient, an: dict[str, str], kobling: int, varehus_url: str
) -> None:
    a = _ny(api, an, kobling, "Slettes")
    assert api.delete(f"{A}/versjoner/{a['versjon_id']}", headers=an).status_code == 204
    b = _ny(api, an, kobling, "Testkjørt")
    api.post(f"{A}/versjoner/{b['versjon_id']}/test", json={"nokler": _fnr(varehus_url, 1)}, headers=an)
    r = api.delete(f"{A}/versjoner/{b['versjon_id']}", headers=an)
    assert r.status_code == 409 and "revisjonsloggen" in r.json()["detail"]


def test_oversikt_og_koblinger(api: TestClient, da: dict[str, str], sb: dict[str, str]) -> None:
    r = api.get(f"{A}/sporringer", headers=da)
    assert r.status_code == 200 and {"navn", "publisert_versjon", "til_godkjenning", "utkast"} <= set(
        r.json()[0]
    )
    k = api.get(f"{A}/koblinger", headers=da).json()
    assert k == [{"id": k[0]["id"], "navn": "varehus", "dialekt": "postgres"}]
    assert api.get(f"{A}/sporringer", headers=sb).status_code == 403
    assert api.get(f"{A}/sporringer/99999", headers=da).status_code == 404


def test_versjonsnummeret_i_oversikten_er_per_sporring(
    api: TestClient, an: dict[str, str], da: dict[str, str], kobling: int
) -> None:
    """Oversikten viser versjonsnummeret til spørringen (v1, v2 …), ikke radens ID i `sporring_versjon`.
    Med flere spørringer er rad-ID-en høyere enn versjonsnummeret (feilen ga «v5 til godkjenning»)."""
    for i in range(3):  # gir de neste versjonsradene høye ID-er
        _ny(api, an, kobling, f"Fyll {i} til versjonsnummer")
    ny = _ny(api, an, kobling, "Én versjon til godkjenning")
    assert ny["versjon_id"] > 1

    def oversikt() -> dict[str, Any]:
        liste = api.get(f"{A}/sporringer", headers=da).json()
        return next(s for s in liste if s["id"] == ny["sporring_id"])

    assert (oversikt()["utkast"], oversikt()["til_godkjenning"]) == (1, None)
    assert api.post(f"{A}/versjoner/{ny['versjon_id']}/send", json={}, headers=an).status_code == 200
    assert (oversikt()["utkast"], oversikt()["til_godkjenning"]) == (None, 1)
    # Etter en publisering og en ny versjon er nummeret 2, ikke en ID.
    assert api.post(f"{A}/versjoner/{ny['versjon_id']}/godkjenn", json={}, headers=da).status_code == 200
    ny2 = api.post(f"{A}/versjoner/{ny['versjon_id']}/ny-versjon", headers=an)
    assert ny2.status_code == 201, ny2.text
    assert (oversikt()["publisert_versjon"], oversikt()["utkast"]) == (1, 2)
