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


# --- Databricks: funksjoner som når ut av sonen, leser hemmeligheter eller filer ---


DATABRICKS_SPERRET = [
    ("secret", "SELECT secret('scope', 'nokkel')"),
    ("try_secret", "SELECT try_secret('scope', 'nokkel')"),
    ("http_request", "SELECT http_request(conn => 'c', method => 'GET', path => '/')"),
    ("read_files", "SELECT * FROM read_files('/Volumes/x')"),
    ("read_files", "SELECT * FROM read_files(path => 's3://b/x', format => 'csv')"),
    ("read_kafka", "SELECT * FROM read_kafka(bootstrapServers => 'x', subscribe => 't')"),
    ("read_kinesis", "SELECT * FROM read_kinesis(streamName => 'x')"),
    ("read_pubsub", "SELECT * FROM read_pubsub(subscriptionId => 'x')"),
    ("read_pulsar", "SELECT * FROM read_pulsar(topic => 'x')"),
    ("read_statestore", "SELECT * FROM read_statestore('/x')"),
    ("read_state_metadata", "SELECT * FROM read_state_metadata('/x')"),
    ("cloud_files", "SELECT * FROM cloud_files('/x', 'csv')"),
    ("ai_query", "SELECT ai_query('endepunkt', 'hei')"),
    ("ai_gen", "SELECT ai_gen('hei')"),
    ("ai_parse_document", "SELECT ai_parse_document(innhold) FROM t"),
    ("ai_classify", "SELECT ai_classify(x, ARRAY('a', 'b')) FROM t"),
    ("ai_summarize_agg", "SELECT ai_summarize_agg(x) FROM t"),
    ("ai_agg", "SELECT ai_agg(x, 'oppsummer') FROM t"),
    ("vector_search", "SELECT * FROM vector_search(index => 'x', query_text => 'y', num_results => 1)"),
    ("remote_query", "SELECT * FROM remote_query('tilkobling', query => 'SELECT 1')"),
    ("event_log", "SELECT * FROM event_log('x')"),
    ("read_csv", "SELECT * FROM read_csv('/x')"),
    ("read_parquet", "SELECT * FROM read_parquet('/x')"),
    ("identifier", "SELECT * FROM IDENTIFIER('datasheet.person')"),
    ("reflect", "SELECT reflect('java.lang.Runtime', 'getRuntime')"),
    ("try_reflect", "SELECT try_reflect('java.lang.Runtime', 'getRuntime')"),
    ("java_method", "SELECT java_method('java.lang.Runtime', 'getRuntime')"),
]


@pytest.mark.parametrize(
    ("navn", "sql"), DATABRICKS_SPERRET, ids=[f"{n}-{i}" for i, (n, _) in enumerate(DATABRICKS_SPERRET)]
)
def test_databricks_sperrede_funksjoner(navn: str, sql: str) -> None:
    melding = _avvist(sql, "databricks")
    assert f"funksjonen {navn}" in melding
    # Også inni en delspørring og en CTE.
    assert "er ikke tillatt" in _avvist(f"SELECT * FROM t WHERE x IN (SELECT * FROM ({sql}) d)", "databricks")
    assert "er ikke tillatt" in _avvist(f"WITH c AS ({sql}) SELECT * FROM c", "databricks")


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT SECRET('s', 'k')",
        "SELECT `secret`('s', 'k')",
        "SELECT system.builtin.secret('s', 'k')",
        "SELECT Http_Request(conn => 'c', method => 'GET', path => '/')",
        "SELECT * FROM t WHERE x = AI_QUERY('e', 'hei')",
        "SELECT * FROM t WHERE x = :aar AND y = try_secret('s', 'k')",
    ],
)
def test_databricks_sperret_uansett_skrivemaate(sql: str) -> None:
    erklaerte = ("aar",) if ":aar" in sql else ()
    assert "er ikke tillatt" in _avvist(sql, "databricks", erklaerte)


def test_sperrede_funksjoner_gjenkjennes_som_kjent_og_anonym() -> None:
    """sqlglot kjenner noen av funksjonene (egen klasse) og andre ikke (`Anonymous`). Begge må fanges,
    også om en ny sqlglot-versjon flytter en funksjon fra den ene gruppen til den andre."""
    import sqlglot
    from sqlglot import exp

    from app.sqlkontroll import SPERRETE_FUNKSJONER, _funksjonsnavn

    for navn, sql in DATABRICKS_SPERRET:
        tre = sqlglot.parse_one(sql, read="databricks")
        funnet = [f for f in tre.find_all(exp.Func) if navn in _funksjonsnavn(f)]
        assert funnet, f"sqlglot fant ikke {navn} i {sql}"
        assert all(n.startswith(SPERRETE_FUNKSJONER) for n in _funksjonsnavn(funnet[0]))

    # Kjente klasser: navnet tas fra sqlglot, ikke fra argumentet (ReadCSV.name er stien).
    for klasse in (
        exp.AIClassify,
        exp.AIAgg,
        exp.AISummarizeAgg,
        exp.ReadCSV,
        exp.ReadParquet,
        exp.VectorSearch,
    ):
        navn = _funksjonsnavn(klasse(this=exp.Literal.string("/x")))
        assert any(n.startswith(SPERRETE_FUNKSJONER) for n in navn), klasse
    # Den samme funksjonen som Anonymous.
    for navn in ("secret", "read_files", "ai_query", "ai_classify", "read_csv", "vector_search"):
        assert _funksjonsnavn(exp.Anonymous(this=navn)) == {navn}


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM csv.`/Volumes/x/fil.csv`",
        "SELECT * FROM json.`s3://bøtte/x`",
        "SELECT * FROM parquet.`abfss://c@k.dfs.core.windows.net/x`",
        "SELECT * FROM delta.`/mnt/x`",
        "SELECT * FROM text.`/x`",
        "SELECT * FROM binaryFile.`/x`",
        "SELECT * FROM `/Volumes/x`",
        "SELECT * FROM t JOIN delta.`/mnt/x` d ON t.a = d.a",
    ],
)
def test_databricks_filsti_som_tabell(sql: str) -> None:
    assert "filsti" in _avvist(sql, "databricks")


def test_databricks_vanlige_funksjoner_er_lov() -> None:
    _ok(
        "SELECT count(*), max(x), coalesce(a, b), lower(navn), current_user(), date_trunc('MONTH', d) "
        "FROM katalog.datasheet.person",
        "databricks",
    )
