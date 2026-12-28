"""Kontroll av SQL i en spørringsversjon, med sqlglot i koblingens dialekt.

Kjøres når en versjon lagres og publiseres, og på nytt før hver kjøring. Kontrollen er en ekstra
sikring; den egentlige sperren er tjenestekontoen som bare kan lese (B1).

Reglene:

- Bare én setning, og den må være `SELECT` eller `WITH`, eventuelt med settoperasjoner
  (`UNION`, `INTERSECT`, `EXCEPT`).
- Ingen DML eller DDL noe sted i treet, heller ikke inni en CTE (`WITH x AS (DELETE ...)`).
  Ingen `SELECT INTO`, ingen `FOR UPDATE`/`FOR SHARE`.
- Ingen funksjoner fra sperrelisten (`pg_sleep`, `pg_read_file`, `dblink*`, `lo_*`, `set_config` ...).
  For Databricks også alt som leser hemmeligheter (`secret`), når nettet (`http_request`, `ai_*`,
  `remote_query`), leser filer eller strømmer direkte (`read_*`, `cloud_files`) eller lar tabellnavnet
  komme fra en verdi (`IDENTIFIER`). Navnet sjekkes både når sqlglot kjenner funksjonen og når den
  er `Anonymous`.
- Ingen tabeller som er en filsti (`` csv.`/sti` ``, `` delta.`s3://...` ``).
- Bare navngitte parametere (`:navn`). De må stemme nøyaktig med de erklærte, pluss de reserverte
  `:nokler` (berikelse) og `:bruker` (fylles alltid av API-et med `bruker_id`).
- SQLAlchemy og sqlglot må finne de samme parameterne. (Et kolon i en kommentar ser ut som en
  parameter for SQLAlchemy, men ikke for sqlglot.)
- En berikelse må bruke `:nokler` og returnere kolonnen `nokkel`. Andre spørringer kan ikke bruke
  `:nokler`.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass

import sqlglot
from sqlalchemy import text
from sqlglot import exp
from sqlglot.errors import ParseError, TokenError

RESERVERTE_PARAMETERE = frozenset({"nokler", "bruker"})
MAKS_LENGDE = 100_000
_PARAMETERNAVN = re.compile(r"^[a-z][a-z0-9_]*$")

# Uttrykk som aldri kan stå noe sted i en godkjent spørring.
_FORBUDTE_NAVN = (
    "Insert", "Update", "Delete", "Merge", "Create", "Drop", "Alter", "TruncateTable", "Command",
    "Copy", "Grant", "Revoke", "Set", "Transaction", "Commit", "Rollback", "Use", "Into", "Lock",
    "LoadData", "Pragma", "Analyze", "Cache", "Uncache", "Refresh", "Kill", "Comment", "Declare",
    "Execute", "Describe", "Show", "Summarize", "Install", "Attach", "Detach", "Export",
)  # fmt: skip
FORBUDTE_UTTRYKK: tuple[type[exp.Expression], ...] = tuple(
    getattr(exp, n) for n in _FORBUDTE_NAVN if hasattr(exp, n)
)

# Funksjoner som kan sove, lese filer, koble ut, skrive eller endre oppsett. Prefiks.
SPERRETE_FUNKSJONER = (
    "pg_sleep",
    "pg_read",
    "pg_ls_",
    "pg_stat_file",
    "pg_file",
    "pg_terminate_backend",
    "pg_cancel_backend",
    "pg_reload_conf",
    "pg_rotate_logfile",
    "pg_promote",
    "pg_switch_wal",
    "pg_create",
    "pg_drop",
    "pg_replication",
    "pg_logical",
    "pg_advisory",
    "pg_try_advisory",
    "pg_notify",
    "pg_import",
    "pg_export",
    "dblink",
    "lo_",
    "set_config",
    "nextval",
    "setval",
    "query_to_xml",
    "table_to_xml",
    "cursor_to_xml",
    "database_to_xml",
    "schema_to_xml",
    "txid_",
    "reflect",
    "ts_stat",
    "xpath",
    "crosstab",
    "try_reflect",
    "java_method",
    # Databricks: hemmeligheter. Tjenestekontoen skal heller ikke ha tilgang til secret scopes.
    "secret",
    "try_secret",
    # Databricks: kall ut av plattformen. `http_request` bruker en UC-tilkobling (USE CONNECTION),
    # `remote_query` Lakehouse Federation, `ai_*` og `vector_search` modell- og søkeendepunkter.
    "http_request",
    "remote_query",
    "ai_",
    "vector_search",
    # Databricks og andre: leser filer, strømmer og tilstand direkte, utenom views og tilganger
    # (read_files, read_kafka, read_kinesis, read_pubsub, read_pulsar, read_statestore,
    # read_state_metadata, read_csv, read_parquet ...).
    "read_",
    "cloud_files",
    "event_log",
    # Databricks: IDENTIFIER(:x) lar en verdi bestemme tabellnavnet.
    "identifier",
)

# Tabeller som egentlig er filer: `csv.`/sti``, `delta.`s3://...``. Skjemanavnet er filformatet.
FILFORMATER = frozenset(
    {"csv", "json", "parquet", "delta", "orc", "avro", "text", "binaryfile", "xml", "file", "cloudfiles"}
)

DIALEKTER = {"postgres": "postgres", "databricks": "databricks"}


class UlovligSql(ValueError):
    """SQL-en kan ikke godkjennes. Meldingen er på norsk og ment for analytikeren."""


@dataclass(frozen=True)
class KontrollertSql:
    sql: str
    parametere: frozenset[str]
    bruker_bruker: bool
    kolonner: tuple[str, ...]


# Tillatte SQL-funksjoner (tillatelsesliste). Ukjente eller dynamiske funksjoner avvises som standard.
TILLATTE_FUNKSJONER: frozenset[str] = frozenset(
    {
        # Aggregater
        "count",
        "sum",
        "avg",
        "min",
        "max",
        "bool_and",
        "bool_or",
        "every",
        "string_agg",
        "array_agg",
        "json_agg",
        "jsonb_agg",
        "json_object_agg",
        "jsonb_object_agg",
        "percentile_cont",
        "percentile_disc",
        "stddev",
        "stddev_pop",
        "stddev_samp",
        "variance",
        "var_pop",
        "var_samp",
        "mode",
        "collect_list",
        "collect_set",
        "approx_count_distinct",
        # Vindu
        "row_number",
        "rank",
        "dense_rank",
        "ntile",
        "percent_rank",
        "cume_dist",
        "lag",
        "lead",
        "first_value",
        "last_value",
        "nth_value",
        # Betingelse / null
        "coalesce",
        "nullif",
        "greatest",
        "least",
        "if",
        "ifnull",
        "nvl",
        "nvl2",
        # Tekst
        "lower",
        "upper",
        "initcap",
        "trim",
        "ltrim",
        "rtrim",
        "btrim",
        "length",
        "char_length",
        "character_length",
        "octet_length",
        "bit_length",
        "substring",
        "substr",
        "left",
        "right",
        "replace",
        "translate",
        "reverse",
        "concat",
        "concat_ws",
        "split_part",
        "split",
        "strpos",
        "position",
        "instr",
        "lpad",
        "rpad",
        "repeat",
        "regexp_replace",
        "regexp_match",
        "regexp_matches",
        "regexp_extract",
        "regexp_substr",
        "format",
        "md5",
        "sha256",
        "encode",
        "decode",
        "ascii",
        "chr",
        "to_char",
        "startswith",
        "endswith",
        "contains",
        "ilike",
        "like",
        "overlay",
        "quote_literal",
        # Tall og matematikk
        "abs",
        "ceil",
        "ceiling",
        "floor",
        "round",
        "trunc",
        "truncate",
        "mod",
        "power",
        "pow",
        "sqrt",
        "exp",
        "ln",
        "log",
        "log10",
        "sign",
        "div",
        "sin",
        "cos",
        "tan",
        "asin",
        "acos",
        "atan",
        "atan2",
        "pi",
        "degrees",
        "radians",
        "width_bucket",
        # Dato og tid
        "now",
        "current_date",
        "current_time",
        "current_timestamp",
        "localtime",
        "localtimestamp",
        "clock_timestamp",
        "statement_timestamp",
        "transaction_timestamp",
        "date_trunc",
        "timestamp_trunc",
        "current_user",
        "current_setting",
        "date_part",
        "extract",
        "age",
        "make_date",
        "make_time",
        "make_timestamp",
        "make_timestamptz",
        "make_interval",
        "to_date",
        "to_timestamp",
        "to_number",
        "date_add",
        "date_sub",
        "datediff",
        "date_diff",
        "months_between",
        "add_months",
        "last_day",
        "next_day",
        "year",
        "month",
        "day",
        "dayofweek",
        "dayofyear",
        "weekofyear",
        "hour",
        "minute",
        "second",
        "quarter",
        "from_unixtime",
        "unix_timestamp",
        "date_format",
        "timestamp_millis",
        "timestamp_seconds",
        "timezone",
        # JSON / Array / Struct
        "json_build_object",
        "jsonb_build_object",
        "json_build_array",
        "jsonb_build_array",
        "json_extract_path",
        "json_extract_path_text",
        "jsonb_extract_path",
        "jsonb_extract_path_text",
        "json_array_length",
        "jsonb_array_length",
        "json_typeof",
        "jsonb_typeof",
        "json_each",
        "jsonb_each",
        "json_each_text",
        "jsonb_each_text",
        "json_array_elements",
        "jsonb_array_elements",
        "json_array_elements_text",
        "jsonb_array_elements_text",
        "json_object_keys",
        "jsonb_object_keys",
        "to_json",
        "to_jsonb",
        "get_json_object",
        "from_json",
        "array",
        "array_length",
        "cardinality",
        "unnest",
        "array_to_string",
        "string_to_array",
        "array_position",
        "array_positions",
        "array_remove",
        "array_cat",
        "array_append",
        "array_prepend",
        "array_contains",
        "size",
        "explode",
        "explode_outer",
        "element_at",
        "slice",
        "sort_array",
        "struct",
        "named_struct",
        "map",
        "map_keys",
        "map_values",
        # Konvertering og div.
        "cast",
        "try_cast",
        "convert",
        "typeof",
        "pg_typeof",
        "generate_series",
        "exploding_generate_series",
        "sequence",
        "bool",
        "int",
        "bigint",
        "smallint",
        "decimal",
        "numeric",
        "float",
        "double",
        "string",
        "text",
        "date",
        "timestamp",
        # Fulltekstsøk (kun ren tekstbehandling, aldri ts_stat)
        "to_tsvector",
        "to_tsquery",
        "plainto_tsquery",
        "phraseto_tsquery",
        "websearch_to_tsquery",
        "ts_rank",
        "ts_rank_cd",
        "ts_headline",
        "setweight",
        "strip",
    }
)


def _funksjonsnavn(node: exp.Func) -> set[str]:
    """Alle navn funksjonen kan ha: navnet slik det står når sqlglot ikke kjenner den (`Anonymous`),
    ellers alle navnene sqlglot kjenner den under."""
    if isinstance(node, exp.Anonymous):
        return {str(node.name).lower()}
    return {n.lower() for n in (node.sql_name(), *type(node).sql_names())}


def _er_filsti(tabell: exp.Table, dialekt: str) -> bool:
    navn = str(tabell.name or "")
    if "/" in navn or ":" in navn:
        return True
    return dialekt == "databricks" and str(tabell.db or "").lower() in FILFORMATER


def kontroller(sql: str, dialekt: str, erklaerte: Iterable[str], *, berikelse: bool) -> KontrollertSql:
    """Kontrollerer SQL-en. Kaster `UlovligSql` med en forklaring hvis den ikke kan godkjennes."""
    if dialekt not in DIALEKTER:
        raise UlovligSql(f"ukjent dialekt {dialekt!r}")
    if not sql or not sql.strip():
        raise UlovligSql("SQL-en er tom")
    if len(sql) > MAKS_LENGDE:
        raise UlovligSql(f"SQL-en er lengre enn {MAKS_LENGDE} tegn")

    try:
        setninger = [s for s in sqlglot.parse(sql, read=DIALEKTER[dialekt]) if s is not None]
    except (ParseError, TokenError) as e:
        raise UlovligSql(f"SQL-en kan ikke tolkes: {str(e).splitlines()[0]}") from None
    if len(setninger) != 1:
        raise UlovligSql(f"bare én setning er tillatt, fant {len(setninger)}")
    tre = setninger[0]

    if not isinstance(tre, exp.Select | exp.SetOperation | exp.Subquery):
        raise UlovligSql(f"bare SELECT og WITH er tillatt, ikke {tre.key.upper()}")
    for node in tre.walk():
        if isinstance(node, FORBUDTE_UTTRYKK):
            raise UlovligSql(_forklar_forbudt(node))
        if isinstance(node, exp.Func) and not isinstance(
            node,
            exp.Binary
            | exp.Connector
            | exp.Unary
            | exp.Case
            | exp.Between
            | exp.In
            | exp.Is
            | exp.Like
            | exp.ILike,
        ):
            navn_sett = _funksjonsnavn(node)
            for navn in sorted(navn_sett):
                if navn.startswith(SPERRETE_FUNKSJONER):
                    raise UlovligSql(f"funksjonen {navn} er ikke tillatt")
            if not (navn_sett & TILLATTE_FUNKSJONER):
                fnavn = sorted(navn_sett)[0] if navn_sett else node.key
                raise UlovligSql(f"funksjonen {fnavn} er ikke på listen over tillatte funksjoner")
        if isinstance(node, exp.Table) and _er_filsti(node, dialekt):
            raise UlovligSql(
                f"tabellen {node.sql(DIALEKTER[dialekt])} er en filsti; les bare fra tabeller og views"
            )

    parametere = _parametere(tre, sql)
    erklaerte_sett = set(erklaerte)
    if reserverte := erklaerte_sett & RESERVERTE_PARAMETERE:
        raise UlovligSql(f"parameternavnet {', '.join(sorted(reserverte))} er reservert")
    if mangler := erklaerte_sett - parametere:
        raise UlovligSql(f"erklærte parametere brukes ikke i SQL-en: {', '.join(sorted(mangler))}")
    if ukjente := parametere - erklaerte_sett - RESERVERTE_PARAMETERE:
        raise UlovligSql(f"parametere i SQL-en er ikke erklært: {', '.join(sorted(ukjente))}")

    kolonner = tuple(str(k).lower() for k in tre.named_selects)
    _kontroller_nokkelform(tre, dialekt)
    if berikelse:
        if "nokler" not in parametere:
            raise UlovligSql("en berikelse må bruke parameteren :nokler")
        if "nokkel" not in kolonner:
            raise UlovligSql("en berikelse må returnere kolonnen nokkel (skriv for eksempel fnr AS nokkel)")
    elif "nokler" in parametere:
        raise UlovligSql(":nokler kan bare brukes i en berikelse (en spørring med nøkkeltype)")

    return KontrollertSql(
        sql=sql, parametere=frozenset(parametere), bruker_bruker="bruker" in parametere, kolonner=kolonner
    )


def _parametere(tre: exp.Expression, sql: str) -> set[str]:
    navn: set[str] = set()
    for node in tre.find_all(exp.Placeholder, exp.Parameter):
        p = str(node.name or "")
        if isinstance(node, exp.Parameter) or not _PARAMETERNAVN.match(p):
            raise UlovligSql(
                f"bare navngitte parametere (:navn med små bokstaver) er tillatt, fant {node.sql()!r}"
            )
        navn.add(p)
    sqlalchemy_navn = set(text(sql)._bindparams)  # noqa: SLF001
    if sqlalchemy_navn != navn:
        avvik = ", ".join(sorted(sqlalchemy_navn ^ navn))
        raise UlovligSql(
            f"parameterne kan ikke tolkes entydig ({avvik}); unngå kolon foran ord i tekst og kommentarer"
        )
    return navn


# Hvordan nøkkellisten må stå i hver dialekt, så koblingen kan binde den.
NOKKELFORM = {"postgres": "= ANY(:nokler)", "databricks": "IN (:nokler)"}


def _kontroller_nokkelform(tre: exp.Expression, dialekt: str) -> None:
    for p in tre.find_all(exp.Placeholder):
        if p.name != "nokler":
            continue
        if dialekt == "postgres":
            forelder = p.parent.parent if isinstance(p.parent, exp.Paren) else p.parent
            riktig = isinstance(forelder, exp.Any)
        else:
            riktig = isinstance(p.parent, exp.In) and len(p.parent.expressions) == 1
        if not riktig:
            raise UlovligSql(f"i {dialekt} må nøkkellisten stå som {NOKKELFORM[dialekt]}")


def _forklar_forbudt(node: exp.Expression) -> str:
    if isinstance(node, exp.Into):
        return "SELECT INTO er ikke tillatt"
    if isinstance(node, exp.Lock):
        return "FOR UPDATE og FOR SHARE er ikke tillatt"
    return f"{node.key.upper()} er ikke tillatt, heller ikke inni en CTE eller delspørring"
