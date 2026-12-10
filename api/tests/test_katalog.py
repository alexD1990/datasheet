"""Katalogen: utkast med SQL-kontroll, godkjenningsflyt, publisering (B12) og oppslag."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from sqlalchemy import Connection, Engine, create_engine
from sqlalchemy.exc import DBAPIError

from app import katalog
from app.katalog import KatalogFeil, ParameterDef
from app.sqlkontroll import UlovligSql

ANALYTIKER = "id-analytiker"
DATAANSVARLIG = "id-dataansvarlig"
TILLATTE = ("intern", "personopplysninger")


@pytest.fixture(scope="module")
def eier(ny_metadatabase: str) -> Iterator[Engine]:
    e = create_engine(ny_metadatabase)
    yield e
    e.dispose()


@pytest.fixture
def conn(eier: Engine) -> Iterator[Connection]:
    with eier.connect() as c:
        trans = c.begin()
        yield c
        trans.rollback()


@pytest.fixture
def kobling(conn: Connection) -> int:
    return katalog.opprett_kobling(conn, "varehus", "postgres", "DATASHEET_KOBLING_VAREHUS")


def _utkast(conn: Connection, kobling: int, **valg: object) -> tuple[int, int]:
    s = katalog.opprett_sporring(conn, f"s{id(valg)}{len(valg)}{valg.get('navn', '')}", ANALYTIKER)
    standard: dict[str, object] = {
        "sporring_id": s,
        "sql": "SELECT orgnr, navn FROM datasheet.virksomhet WHERE orgform = :orgform",
        "kobling_id": kobling,
        "dataklasse": "intern",
        "opprettet_av": ANALYTIKER,
        "parametere": [ParameterDef("orgform", "tekst")],
    }
    standard.update({k: v for k, v in valg.items() if k != "navn"})
    return s, katalog.opprett_utkast(conn, **standard)  # type: ignore[arg-type]


def _publiser(conn: Connection, v: int, klasser: tuple[str, ...] = TILLATTE) -> None:
    katalog.send_til_godkjenning(conn, v)
    katalog.publiser(conn, v, godkjent_av=DATAANSVARLIG, tillatte_dataklasser=klasser)


def test_flyten_fra_utkast_til_publisert(conn: Connection, kobling: int) -> None:
    s, v = _utkast(conn, kobling)
    assert katalog.hent_publisert(conn, s) is None
    _publiser(conn, v)
    p = katalog.hent_publisert(conn, s)
    assert p is not None and p.id == v and p.dialekt == "postgres"
    assert p.parametere == (ParameterDef("orgform", "tekst"),)


def test_ulovlig_sql_kan_ikke_lagres(conn: Connection, kobling: int) -> None:
    with pytest.raises(UlovligSql, match="DELETE"):
        _utkast(conn, kobling, sql="WITH x AS (DELETE FROM t RETURNING *) SELECT * FROM x", parametere=[])
    with pytest.raises(UlovligSql, match="ikke erklært"):
        _utkast(conn, kobling, sql="SELECT * FROM t WHERE a = :a", parametere=[])


def test_berikelse_krever_nokkeltype_og_riktig_form(conn: Connection, kobling: int) -> None:
    sql = "SELECT fnr AS nokkel, etternavn FROM datasheet.person WHERE fnr = ANY(:nokler)"
    _utkast(conn, kobling, sql=sql, parametere=[], inn_nokkeltype="fnr")
    with pytest.raises(UlovligSql, match="bare brukes i en berikelse"):
        _utkast(conn, kobling, sql=sql, parametere=[])
    with pytest.raises(KatalogFeil, match="ukjent nøkkeltype"):
        _utkast(conn, kobling, sql=sql, parametere=[], inn_nokkeltype="personnr")


def test_dataklasse_utenfor_listen_kan_ikke_publiseres(conn: Connection, kobling: int) -> None:
    """B12: en versjon kan ikke publiseres med en dataklasse som ikke er godkjent for kanalen."""
    _, v = _utkast(conn, kobling, dataklasse="hemmelig")
    katalog.send_til_godkjenning(conn, v)
    with pytest.raises(KatalogFeil, match="ikke godkjent for kanalen"):
        katalog.publiser(conn, v, godkjent_av=DATAANSVARLIG, tillatte_dataklasser=TILLATTE)


def test_ingen_kan_godkjenne_sin_egen_versjon(conn: Connection, kobling: int) -> None:
    _, v = _utkast(conn, kobling)
    katalog.send_til_godkjenning(conn, v)
    with pytest.raises(KatalogFeil, match="egen versjon"):
        katalog.publiser(conn, v, godkjent_av=ANALYTIKER, tillatte_dataklasser=TILLATTE)


def test_publisering_trekker_forrige_versjon(conn: Connection, kobling: int) -> None:
    s, v1 = _utkast(conn, kobling)
    _publiser(conn, v1)
    v2 = katalog.opprett_utkast(
        conn,
        sporring_id=s,
        sql="SELECT orgnr FROM datasheet.virksomhet WHERE orgform = :orgform",
        kobling_id=kobling,
        dataklasse="intern",
        opprettet_av=ANALYTIKER,
        parametere=[ParameterDef("orgform", "tekst")],
    )
    _publiser(conn, v2)
    assert katalog.hent_versjon(conn, v1).status == "trukket"
    assert katalog.hent_versjon(conn, v2).versjon == 2
    assert katalog.hent_publisert(conn, s).id == v2  # type: ignore[union-attr]


def test_kan_bare_publisere_det_som_er_sendt_til_godkjenning(conn: Connection, kobling: int) -> None:
    _, v = _utkast(conn, kobling)
    with pytest.raises(KatalogFeil, match="ikke til godkjenning"):
        katalog.publiser(conn, v, godkjent_av=DATAANSVARLIG, tillatte_dataklasser=TILLATTE)


def test_avvist_versjon_kan_endres_og_sendes_paa_nytt(conn: Connection, kobling: int) -> None:
    _, v = _utkast(conn, kobling)
    katalog.send_til_godkjenning(conn, v)
    katalog.avvis(conn, v)
    assert katalog.hent_versjon(conn, v).status == "utkast"
    with pytest.raises(KatalogFeil):
        katalog.avvis(conn, v)


def test_databasen_stopper_egen_godkjenning_ogsaa_utenom_koden(conn: Connection, kobling: int) -> None:
    from sqlalchemy import text

    _, v = _utkast(conn, kobling)
    katalog.send_til_godkjenning(conn, v)
    with pytest.raises(DBAPIError, match="ikke_egen_godkjenning"), conn.begin_nested():
        conn.execute(
            text(
                "UPDATE sporring_versjon SET status='publisert', godkjent_av=:a, godkjent=now() WHERE id=:v"
            ),
            {"a": ANALYTIKER, "v": v},
        )


def test_katalogen_viser_bare_det_gruppen_har_tilgang_til(conn: Connection, kobling: int) -> None:
    s1, v1 = _utkast(conn, kobling, navn="a")
    s2, v2 = _utkast(
        conn,
        kobling,
        navn="b",
        sql="SELECT fnr AS nokkel FROM datasheet.person WHERE fnr = ANY(:nokler)",
        parametere=[],
        inn_nokkeltype="fnr",
        dataklasse="personopplysninger",
    )
    s3, v3 = _utkast(conn, kobling, navn="c")  # ikke publisert
    for v in (v1, v2):
        _publiser(conn, v)
    katalog.gi_tilgang(conn, s1, "saksbehandlere", maks_rader=10)
    katalog.gi_tilgang(conn, s1, "kontroll", krever_formaal=False, maks_rader=50)
    katalog.gi_tilgang(conn, s2, "saksbehandlere")
    katalog.gi_tilgang(conn, s3, "saksbehandlere")

    def ider(
        grupper: list[str], klasser: tuple[str, ...] = TILLATTE, nokkeltype: str | None = None
    ) -> set[int]:
        return {
            o.id for o in katalog.hent_katalog(conn, grupper, klasser, nokkeltype) if o.id in (s1, s2, s3)
        }

    assert ider(["saksbehandlere"]) == {s1, s2}
    assert ider(["analytikere"]) == set()
    assert ider([]) == set()
    assert ider(["saksbehandlere"], nokkeltype="fnr") == {s2}
    assert ider(["saksbehandlere"], nokkeltype="orgnr") == set()
    assert ider(["saksbehandlere"], klasser=("intern",)) == {s1}  # dataklassen er trukket tilbake

    # Flere grupper (B16): høyeste radgrense, og formål kreves hvis én av gruppene krever det.
    o = next(o for o in katalog.hent_katalog(conn, ["saksbehandlere", "kontroll"], TILLATTE) if o.id == s1)
    assert (o.krever_formaal, o.maks_rader) == (True, 50)
    o = next(o for o in katalog.hent_katalog(conn, ["kontroll"], TILLATTE) if o.id == s1)
    assert (o.krever_formaal, o.maks_rader) == (False, 50)
