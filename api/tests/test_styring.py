"""Styring: søk og eksport i revisjonsloggen, verifisering, statistikk, avvik og styringsloggen.

Mot en nymigrert metadatabase med API-ets databasebruker og demo-varehuset.
"""

from __future__ import annotations

import csv
import io
import os
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, text

from app import katalog
from app.main import lag_app
from app.styring import noytraliser
from tests.conftest import Utsteder, lag_innstillinger, migrer_paa_nytt

KOBLING_REF = "DATASHEET_KOBLING_STYRINGSTEST"
S = "/api/v1/styring"
BERIK_SQL = "SELECT p.fnr AS nokkel, p.fornavn FROM datasheet.person p WHERE p.fnr = ANY(:nokler)"


@pytest.fixture(scope="module")
def eier(metadata_url: str, varehus_url: str) -> Iterator[Engine]:
    migrer_paa_nytt(metadata_url)
    gammel = os.environ.get(KOBLING_REF)
    os.environ[KOBLING_REF] = varehus_url
    e = create_engine(metadata_url)
    yield e
    e.dispose()
    if gammel is None:
        os.environ.pop(KOBLING_REF, None)
    else:
        os.environ[KOBLING_REF] = gammel


@pytest.fixture(scope="module")
def sporring(eier: Engine) -> int:
    with eier.begin() as conn:
        k = katalog.opprett_kobling(conn, "varehus", "postgres", KOBLING_REF)
        s = katalog.opprett_sporring(conn, "Fornavn fra fnr", "id-analytiker")
        v = katalog.opprett_utkast(
            conn,
            sporring_id=s,
            sql=BERIK_SQL,
            kobling_id=k,
            dataklasse="personopplysninger",
            opprettet_av="id-analytiker",
            inn_nokkeltype="fnr",
        )
        katalog.send_til_godkjenning(conn, v)
        katalog.publiser(conn, v, godkjent_av="id-dataansvarlig", tillatte_dataklasser=["personopplysninger"])
        katalog.gi_tilgang(conn, s, "saksbehandlere", krever_formaal=True, maks_rader=100)
    return s


@pytest.fixture(scope="module")
def fnr(varehus_url: str) -> list[str]:
    e = create_engine(varehus_url)
    try:
        with e.connect() as conn:
            return list(conn.execute(text("SELECT fnr FROM datasheet.person ORDER BY fnr LIMIT 5")).scalars())
    finally:
        e.dispose()


@pytest.fixture
def lag_api(api_db_url: str, jwks_fil: Path, sporring: int) -> Callable[..., Any]:
    @contextmanager
    def lag(**overstyr: Any) -> Iterator[TestClient]:
        i = lag_innstillinger(api_db_url, jwks_fil).model_copy(
            update={
                "tillatte_dataklasser": "personopplysninger",
                "analytiker_grupper": "analytikere",
                "dataansvarlig_grupper": "dataansvarlige",
                "styring_grupper": "dataansvarlige,revisjon",
                # Standard i testene: hele døgnet er arbeidstid, og terskler som ikke nås.
                "arbeidstid": "00:00-23:59",
                "arbeidsdager": "1-7",
                "avvik_mange_oppslag": 1000,
                "avvik_mange_avviste": 1000,
                **overstyr,
            }
        )
        with TestClient(lag_app(i)) as k:
            yield k

    return lag


def _hode(utsteder: Utsteder, sub: str, navn: str, *grupper: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {utsteder.token(sub=sub, preferred_username=navn, groups=list(grupper))}"
    }


@pytest.fixture
def da(utsteder: Utsteder) -> dict[str, str]:
    return _hode(utsteder, "id-dataansvarlig", "dataansvarlig", "dataansvarlige")


@pytest.fixture
def revisor(utsteder: Utsteder) -> dict[str, str]:
    return _hode(utsteder, "id-revisor", "revisor", "revisjon")


def _sb(utsteder: Utsteder, n: int = 1) -> dict[str, str]:
    return _hode(utsteder, f"id-sb-{n}", f"saksbehandler{n}", "saksbehandlere")


def _berik(
    api: TestClient, hode: dict[str, str], sporring: int, nokler: list[str], formaal: str | None = "sak 1"
) -> Any:
    return api.post(f"/api/v1/berik/{sporring}", json={"nokler": nokler, "formaal": formaal}, headers=hode)


def _styringslogg(eier: Engine) -> list[dict[str, Any]]:
    with eier.connect() as conn:
        return [dict(r) for r in conn.execute(text("SELECT * FROM styringslogg ORDER BY id")).mappings()]


def _avvik(eier: Engine, bruker_id: str) -> list[tuple[str, str]]:
    with eier.connect() as conn:
        return [
            tuple(r)
            for r in conn.execute(
                text("SELECT regel, alvorlighet FROM avvik WHERE bruker_id = :b ORDER BY id"),
                {"b": bruker_id},
            )
        ]


# --- søk og eksport ---


def test_sok_i_loggen_med_filter_og_styringslogg(
    lag_api: Any, utsteder: Utsteder, da: dict[str, str], sporring: int, fnr: list[str], eier: Engine
) -> None:
    with lag_api() as api:
        sb = _sb(utsteder, 10)
        assert _berik(api, sb, sporring, fnr[:2], "Sak 99").status_code == 200
        assert _berik(api, sb, sporring, fnr[2:3], None).status_code == 400  # avvist: mangler formål
        for_sok = len(_styringslogg(eier))

        r = api.get(f"{S}/logg", params={"bruker": "saksbehandler10"}, headers=da)
        assert r.status_code == 200, r.text
        assert r.json()["totalt"] == 2
        assert [x["status"] for x in r.json()["rader"]] == ["avvist", "ok"]
        assert r.json()["rader"][1]["parametre"] == {"nokler": fnr[:2]}

        # Hvem har slått opp dette fødselsnummeret? Også med mellomrom, slik det står i en sak.
        n = fnr[1]
        r = api.get(f"{S}/logg", params={"nokkel": f"{n[:6]} {n[6:]}"}, headers=da)
        assert {x["bruker"] for x in r.json()["rader"]} == {"saksbehandler10"}
        assert (
            api.get(f"{S}/logg", params={"bruker": "id-sb-10", "status": "ok"}, headers=da).json()["totalt"]
            == 1
        )
        assert (
            api.get(f"{S}/logg", params={"sporring_id": sporring, "test": True}, headers=da).json()["totalt"]
            == 0
        )
        idag = datetime.now(ZoneInfo("Europe/Oslo")).date().isoformat()
        assert (
            api.get(f"{S}/logg", params={"fra": idag, "til": idag, "bruker": "id-sb-10"}, headers=da).json()[
                "totalt"
            ]
            == 2
        )
        assert api.get(f"{S}/logg", params={"til": "2000-01-01"}, headers=da).json()["totalt"] == 0
        assert api.get(f"{S}/logg", params={"status": "slettet"}, headers=da).status_code == 422

        # Hvert søk står i styringsloggen, med filteret og antall rader.
        sok = _styringslogg(eier)[for_sok:]
        assert [s["handling"] for s in sok] == ["logg_sok"] * 6
        assert sok[0]["bruker_id"] == "id-dataansvarlig"
        assert sok[0]["detaljer"] == {"bruker": "saksbehandler10", "side": "1"}
        assert sok[1]["detaljer"]["nokkel"] == f"{n[:6]} {n[6:]}"
        assert sok[0]["antall_rader"] == 2

        # Én bestemt kjøring, som lenken fra et avvik. Filteret logges også.
        funnet = api.get(f"{S}/logg", params={"bruker": "id-sb-10", "status": "ok"}, headers=da).json()
        ok = funnet["rader"][0]
        en = api.get(f"{S}/logg", params={"kjoring_id": ok["kjoring_id"]}, headers=da)
        assert [x["kjoring_id"] for x in en.json()["rader"]] == [ok["kjoring_id"]]
        ingen = "00000000-0000-4000-8000-000000000000"
        assert api.get(f"{S}/logg", params={"kjoring_id": ingen}, headers=da).json()["totalt"] == 0
        assert api.get(f"{S}/logg", params={"kjoring_id": "ikke-en-uuid"}, headers=da).status_code == 422
        assert _styringslogg(eier)[-1]["detaljer"]["kjoring_id"] == ingen


def test_csv_eksport_noytraliserer_formler(
    lag_api: Any, utsteder: Utsteder, da: dict[str, str], sporring: int, fnr: list[str], eier: Engine
) -> None:
    farlige = ['=HYPERLINK("http://x")', "+47 sak", "-1+2", "@SUM(A1)", "\tsak", "\rsak"]
    with lag_api() as api:
        sb = _sb(utsteder, 11)
        for f in farlige:
            assert _berik(api, sb, sporring, fnr[:1], f).status_code == 200, f
        r = api.get(f"{S}/logg.csv", params={"bruker": "id-sb-11"}, headers=da)
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv")
    assert "attachment" in r.headers["content-disposition"]
    assert r.text.startswith("﻿")
    rader = list(csv.reader(io.StringIO(r.text.lstrip("﻿")), delimiter=";"))
    hode, data = rader[0], rader[1:]
    assert hode[:5] == ["id", "kjoring_id", "tid", "bruker_id", "bruker"]
    formaal = [rad[hode.index("formaal")] for rad in data]
    # Tabulator og vognretur foran fjernes allerede når formålet trimmes; resten får en apostrof.
    assert formaal == ["'" + f for f in farlige[:4]] + ["sak", "sak"]
    assert all(rad[hode.index("parametre")] == f"nokler={fnr[0]}" for rad in data)
    assert _styringslogg(eier)[-1]["handling"] == "logg_eksport"
    assert _styringslogg(eier)[-1]["antall_rader"] == 6


def test_noytraliser() -> None:
    assert noytraliser("=1+1") == "'=1+1"
    assert noytraliser("Sak =1") == "Sak =1"
    assert noytraliser(None) == ""
    assert noytraliser(-5) == "'-5"
    assert noytraliser(12) == "12"
    assert noytraliser("\tcmd") == "'\tcmd"
    assert noytraliser("\rcmd") == "'\rcmd"
    assert noytraliser("+47") == "'+47"
    assert noytraliser("@x") == "'@x"


# --- verifisering ---


def test_verifisering_av_begge_kjedene_logges(lag_api: Any, da: dict[str, str], eier: Engine) -> None:
    with lag_api() as api:
        r = api.get(f"{S}/logg/verifiser", headers=da)
        assert r.status_code == 200
        v = r.json()
        assert v["ok"] and v["styringslogg"]["ok"], v
        assert _styringslogg(eier)[-1]["handling"] == "logg_verifisering"
        assert _styringslogg(eier)[-1]["detaljer"]["ok"] == "true"

        # Eieren endrer en rad i styringsloggen (skjuler et søk): verifiseringen finner det.
        with eier.begin() as conn:
            conn.execute(text("ALTER TABLE styringslogg DISABLE TRIGGER USER"))
            conn.execute(
                text(
                    "UPDATE styringslogg SET bruker = 'noen andre' WHERE id = (SELECT min(id) FROM styringslogg)"
                )
            )
            conn.execute(text("ALTER TABLE styringslogg ENABLE TRIGGER USER"))
        v = api.get(f"{S}/logg/verifiser", headers=da).json()
    assert v["ok"] and not v["styringslogg"]["ok"]
    assert v["styringslogg"]["feil"][0]["feil"].startswith("innholdet er endret")


# --- statistikk ---


def test_statistikk_per_sporring_bruker_og_uke(
    lag_api: Any, utsteder: Utsteder, da: dict[str, str], sporring: int, fnr: list[str], eier: Engine
) -> None:
    with lag_api() as api:
        sb = _sb(utsteder, 12)
        _berik(api, sb, sporring, fnr[:1])
        _berik(api, sb, sporring, fnr[:1], None)
        r = api.get(f"{S}/statistikk", headers=da)
    assert r.status_code == 200
    s = r.json()
    bruker = next(b for b in s["per_bruker"] if b["noekkel"] == "id-sb-12")
    assert (bruker["navn"], bruker["antall"], bruker["ok"], bruker["avvist"]) == ("saksbehandler12", 2, 1, 1)
    assert s["per_sporring"][0]["navn"] == "Fornavn fra fnr"
    assert s["per_uke"][-1]["noekkel"] == datetime.now(ZoneInfo("Europe/Oslo")).strftime("%G-U%V")
    assert _styringslogg(eier)[-1]["handling"] == "statistikk"


# --- avvik ---


def test_overvaket_nokkel_gir_avvik_og_lagres_som_hmac(
    lag_api: Any, utsteder: Utsteder, da: dict[str, str], sporring: int, fnr: list[str], eier: Engine
) -> None:
    with lag_api() as api:
        r = api.post(
            f"{S}/overvakede-nokler",
            json={"liste": "Ansatte", "nokkeltype": "fnr", "nokler": [f"{fnr[4][:6]} {fnr[4][6:]}", "123"]},
            headers=da,
        )
        assert r.json() == {
            "lagt_til": 1,
            "fantes_fra_for": 0,
            "ugyldige": [{"verdi": "123", "grunn": "må ha 11 sifre"}],
        }
        with eier.connect() as conn:
            lagret = conn.execute(text("SELECT nokkel_hash FROM overvaket_nokkel")).scalars().all()
        assert fnr[4] not in "".join(lagret)
        assert api.get(f"{S}/overvakede-nokler", headers=da).json()[0] | {"opprettet": None} == {
            "liste": "Ansatte",
            "nokkeltype": "fnr",
            "antall": 1,
            "opprettet": None,
        }

        sb = _sb(utsteder, 13)
        assert _berik(api, sb, sporring, fnr[3:5]).status_code == 200
        assert _avvik(eier, "id-sb-13") == [("overvaket_nokkel", "hoy")]
        liste = api.get(f"{S}/avvik", headers=da).json()
        a = next(x for x in liste if x["bruker_id"] == "id-sb-13")
        assert a["beskrivelse"] == "Oppslag på 1 nøkkel fra listen «Ansatte»."
        assert a["sporring"] == "Fornavn fra fnr"
        assert _styringslogg(eier)[-1]["handling"] == "avvik_sok"

        # Testkjøringer gir aldri avvik.
        with eier.connect() as conn:
            v = conn.execute(
                text("SELECT id FROM sporring_versjon WHERE sporring_id = :s"), {"s": sporring}
            ).scalar_one()
        an = _hode(utsteder, "id-analytiker-2", "analytiker2", "analytikere")
        assert (
            api.post(f"/api/v1/admin/versjoner/{v}/test", json={"nokler": [fnr[4]]}, headers=an).status_code
            == 200
        )
        assert _avvik(eier, "id-analytiker-2") == []

        assert api.delete(f"{S}/overvakede-nokler/Ansatte", headers=da).json() == {"slettet": 1}


def test_utenfor_arbeidstid(
    lag_api: Any, utsteder: Utsteder, sporring: int, fnr: list[str], eier: Engine
) -> None:
    i_dag = datetime.now(ZoneInfo("Europe/Oslo")).isoweekday()
    annen_dag = 1 if i_dag != 1 else 2
    with lag_api(arbeidsdager=str(annen_dag)) as api:
        sb = _sb(utsteder, 14)
        assert _berik(api, sb, sporring, fnr[:1]).status_code == 200
        assert _berik(api, sb, sporring, fnr[:1], None).status_code == 400  # avvist: ikke utenfor arbeidstid
    assert _avvik(eier, "id-sb-14") == [("utenfor_arbeidstid", "lav")]


def test_mange_oppslag_og_mange_avviste_meldes_en_gang(
    lag_api: Any, utsteder: Utsteder, sporring: int, fnr: list[str], eier: Engine
) -> None:
    with lag_api(avvik_mange_oppslag=3, avvik_mange_avviste=2) as api:
        sb = _sb(utsteder, 15)
        for _ in range(5):
            assert _berik(api, sb, sporring, fnr[:1]).status_code == 200
        for _ in range(3):
            assert _berik(api, sb, sporring, fnr[:1], None).status_code == 400
    assert _avvik(eier, "id-sb-15") == [("mange_oppslag", "middels"), ("mange_avviste", "middels")]


def test_avvik_behandles_en_gang_av_dataansvarlig(
    lag_api: Any,
    utsteder: Utsteder,
    da: dict[str, str],
    revisor: dict[str, str],
    sporring: int,
    fnr: list[str],
    eier: Engine,
) -> None:
    with lag_api(arbeidsdager="1" if datetime.now(ZoneInfo("Europe/Oslo")).isoweekday() != 1 else "2") as api:
        sb = _sb(utsteder, 16)
        _berik(api, sb, sporring, fnr[:1])
        with eier.connect() as conn:
            aid = conn.execute(text("SELECT id FROM avvik WHERE bruker_id = 'id-sb-16'")).scalar_one()
        # Revisoren (bare styring) ser avvikene, men kan ikke behandle dem.
        assert any(a["id"] == aid for a in api.get(f"{S}/avvik", headers=revisor).json())
        assert api.post(f"{S}/avvik/{aid}/behandlet", json={}, headers=revisor).status_code == 403
        r = api.post(f"{S}/avvik/{aid}/behandlet", json={"kommentar": "Kveldsvakt"}, headers=da)
        assert r.status_code == 200
        assert api.post(f"{S}/avvik/{aid}/behandlet", json={}, headers=da).status_code == 409
        assert api.post(f"{S}/avvik/99999/behandlet", json={}, headers=da).status_code == 404
        behandlet = api.get(f"{S}/avvik", params={"behandlet": "ja"}, headers=da).json()
        a = next(x for x in behandlet if x["id"] == aid)
        assert (a["behandlet_av"], a["behandlet_kommentar"]) == ("id-dataansvarlig", "Kveldsvakt")
        assert all(x["id"] != aid for x in api.get(f"{S}/avvik", headers=da).json())


def test_styringsloggen_kan_leses_og_lesingen_logges(lag_api: Any, da: dict[str, str], eier: Engine) -> None:
    with lag_api() as api:
        r = api.get(f"{S}/styringslogg", params={"grense": 5}, headers=da)
    assert r.status_code == 200 and len(r.json()) <= 5
    assert _styringslogg(eier)[-1]["handling"] == "styringslogg_sok"
