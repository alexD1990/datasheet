"""SQL-kontrollen: bare én SELECT/WITH, ingen DML/DDL, sperrede funksjoner, parametere og berikelse."""

from __future__ import annotations

import pytest

from app.sqlkontroll import UlovligSql, kontroller

DIALEKTER = ["postgres", "databricks"]


def _ok(
    sql: str, dialekt: str = "postgres", erklaerte: tuple[str, ...] = (), berikelse: bool = False
) -> None:
    kontroller(sql, dialekt, erklaerte, berikelse=berikelse)


def _avvist(
    sql: str, dialekt: str = "postgres", erklaerte: tuple[str, ...] = (), berikelse: bool = False
) -> str:
    with pytest.raises(UlovligSql) as e:
        kontroller(sql, dialekt, erklaerte, berikelse=berikelse)
    return str(e.value)


# --- lovlige spørringer ---


@pytest.mark.parametrize("dialekt", DIALEKTER)
@pytest.mark.parametrize(
    "sql",
    [
        "SELECT 1",
        "SELECT 1;",
        "select fnr, etternavn from datasheet.person where postnr = :postnr",
        "WITH a AS (SELECT orgnr FROM datasheet.virksomhet) SELECT * FROM a WHERE orgnr = :postnr",
        "SELECT orgnr FROM datasheet.virksomhet WHERE 1 = :postnr UNION ALL SELECT orgnr FROM datasheet.rolle",
        "SELECT x FROM t WHERE y = :postnr INTERSECT SELECT x FROM u",
        "SELECT x FROM t WHERE y = :postnr EXCEPT SELECT x FROM u",
        "(SELECT x FROM t WHERE y = :postnr)",
        "SELECT x FROM t WHERE y = :postnr -- kommentar uten kolon",
    ],
)
def test_lovlig(sql: str, dialekt: str) -> None:
    erklaerte = ("postnr",) if ":postnr" in sql else ()
    _ok(sql, dialekt, erklaerte)


def test_berikelse_postgres() -> None:
    k = kontroller(
        "SELECT fnr AS nokkel, etternavn FROM datasheet.person WHERE fnr = ANY(:nokler)",
        "postgres",
        (),
        berikelse=True,
    )
    assert k.parametere == {"nokler"}
    assert k.kolonner == ("nokkel", "etternavn")


def test_berikelse_databricks() -> None:
    _ok("SELECT fnr AS nokkel FROM datasheet.person WHERE fnr IN (:nokler)", "databricks", berikelse=True)


def test_bruker_er_reservert_og_lov_aa_bruke() -> None:
    k = kontroller("SELECT * FROM t WHERE saksbehandler = :bruker", "postgres", (), berikelse=False)
    assert k.bruker_bruker


# --- ulovlige setninger ---


@pytest.mark.parametrize("dialekt", DIALEKTER)
@pytest.mark.parametrize(
    ("sql", "melding"),
    [
        ("SELECT 1; SELECT 2", "bare én setning"),
        ("SELECT 1; DELETE FROM t", "bare én setning"),
        ("DELETE FROM t", "bare SELECT og WITH"),
        ("UPDATE t SET x = 1", "bare SELECT og WITH"),
        ("INSERT INTO t VALUES (1)", "bare SELECT og WITH"),
        ("DROP TABLE t", "bare SELECT og WITH"),
        ("CREATE TABLE t (x int)", "bare SELECT og WITH"),
        ("TRUNCATE t", "bare SELECT og WITH"),
        ("GRANT SELECT ON t TO PUBLIC", "bare SELECT og WITH"),
        ("COPY t TO '/tmp/x'", "bare SELECT og WITH"),
        ("VALUES (1)", "bare SELECT og WITH"),
        ("WITH x AS (DELETE FROM t RETURNING *) SELECT * FROM x", "DELETE er ikke tillatt"),
        ("WITH x AS (UPDATE t SET a = 1 RETURNING *) SELECT * FROM x", "UPDATE er ikke tillatt"),
        ("WITH x AS (INSERT INTO t VALUES (1) RETURNING *) SELECT * FROM x", "INSERT er ikke tillatt"),
        ("SELECT * INTO ny_tabell FROM t", "SELECT INTO"),
        ("SELECT * FROM t FOR UPDATE", "FOR UPDATE"),
        ("SELECT * FROM t FOR SHARE", "FOR UPDATE"),
        ("", "tom"),
        ("   ", "tom"),
        ("SELEC x FRM t", "kan ikke tolkes"),
    ],
)
def test_ulovlige_setninger(sql: str, melding: str, dialekt: str) -> None:
    assert melding in _avvist(sql, dialekt)


def test_ulovlig_inni_union_og_delsporring() -> None:
    _avvist("SELECT 1 UNION ALL (WITH x AS (DELETE FROM t RETURNING 1) SELECT * FROM x)")
    _avvist("SELECT * FROM (SELECT * INTO y FROM t) z")


@pytest.mark.parametrize(
    "funksjon",
    [
        "pg_sleep(10)",
        "pg_catalog.pg_sleep(10)",
        '"pg_sleep"(10)',
        "pg_read_file('/etc/passwd')",
        "pg_read_binary_file('/etc/passwd')",
        "pg_ls_dir('/')",
        "dblink('host=evil', 'SELECT 1')",
        "dblink_connect('host=evil')",
        "lo_import('/etc/passwd')",
        "lo_export(1, '/tmp/x')",
        "set_config('statement_timeout', '0', false)",
        "pg_terminate_backend(1)",
        "pg_cancel_backend(1)",
        "pg_reload_conf()",
        "nextval('s')",
        "pg_advisory_lock(1)",
        "query_to_xml('select 1', true, true, '')",
    ],
)
def test_sperrede_funksjoner(funksjon: str) -> None:
    assert "er ikke tillatt" in _avvist(f"SELECT {funksjon}")
    assert "er ikke tillatt" in _avvist(f"SELECT * FROM t WHERE x IN (SELECT {funksjon})")


def test_sperret_funksjon_som_tabell() -> None:
    assert "pg_read_file" in _avvist("SELECT * FROM pg_read_file('/etc/passwd')")


def test_vanlige_funksjoner_er_lov() -> None:
    _ok("SELECT count(*), max(x), coalesce(a, b), lower(navn), current_setting('application_name') FROM t")


# --- parametere ---


def test_parametere_maa_stemme_med_erklaerte() -> None:
    assert "brukes ikke" in _avvist("SELECT 1", erklaerte=("aar",))
    assert "ikke erklært" in _avvist("SELECT * FROM t WHERE aar = :aar")
    assert "ikke erklært" in _avvist("SELECT * FROM t WHERE aar = :aar AND x = :x", erklaerte=("aar",))
    _ok("SELECT * FROM t WHERE aar = :aar AND aar2 = :aar", erklaerte=("aar",))


@pytest.mark.parametrize("navn", ["nokler", "bruker"])
def test_reserverte_navn_kan_ikke_erklaeres(navn: str) -> None:
    assert "reservert" in _avvist(f"SELECT * FROM t WHERE x = :{navn}", erklaerte=(navn,))


@pytest.mark.parametrize("sql", ["SELECT * FROM t WHERE x = $1", "SELECT * FROM t WHERE x = ?"])
def test_posisjonsparametere_avvises(sql: str) -> None:
    assert "navngitte parametere" in _avvist(sql)


def test_kolon_i_kommentar_avvises() -> None:
    assert "entydig" in _avvist("SELECT * FROM t WHERE x = :aar -- endret kl :30", erklaerte=("aar",))


def test_kolon_i_tekst_er_lov_naar_det_ikke_ser_ut_som_parameter() -> None:
    _ok("SELECT 'kl 12:30' AS tid, x::text FROM t")


# --- berikelse ---


def test_berikelse_krever_nokler() -> None:
    assert ":nokler" in _avvist("SELECT fnr AS nokkel FROM datasheet.person", berikelse=True)


def test_berikelse_krever_kolonnen_nokkel() -> None:
    melding = _avvist("SELECT fnr FROM datasheet.person WHERE fnr = ANY(:nokler)", berikelse=True)
    assert "kolonnen nokkel" in melding
    _avvist("SELECT * FROM datasheet.person WHERE fnr = ANY(:nokler)", berikelse=True)


def test_nokler_bare_i_berikelse() -> None:
    assert "bare brukes i en berikelse" in _avvist("SELECT fnr AS nokkel FROM t WHERE fnr = ANY(:nokler)")


def test_ukjent_dialekt() -> None:
    assert "ukjent dialekt" in _avvist("SELECT 1", dialekt="oracle")


def test_for_lang_sql() -> None:
    assert "lengre enn" in _avvist("SELECT 1" + " " * 100_000)


def test_nokkelform_per_dialekt() -> None:
    assert "= ANY(:nokler)" in _avvist("SELECT fnr AS nokkel FROM t WHERE fnr IN (:nokler)", berikelse=True)
    assert "IN (:nokler)" in _avvist(
        "SELECT fnr AS nokkel FROM t WHERE fnr = ANY(:nokler)", dialekt="databricks", berikelse=True
    )
