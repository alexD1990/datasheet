"""Koblingene: Postgres mot demo-varehuset, Databricks med enhetstester."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from typing import Any

import pytest
from sqlalchemy.exc import DBAPIError

from app.koblinger import KoblingsFeil, Tidsavbrudd, lag_kobling
from app.koblinger.databricks import DatabricksKobling
from app.koblinger.postgres import PostgresKobling

KID = uuid.UUID("12345678-1234-5678-1234-567812345678")


# --- lag_kobling ---


def test_hemmelighet_leses_fra_miljovariabelen() -> None:
    k = lag_kobling(
        "postgres", "DATASHEET_KOBLING_X", {"DATASHEET_KOBLING_X": "postgresql+psycopg://a:b@h/d"}
    )
    assert isinstance(k, PostgresKobling)


@pytest.mark.parametrize(
    "ref", ["DATASHEET_METADATA_URL", "PATH", "datasheet_kobling_x", "DATASHEET_KOBLING_"]
)
def test_hemmelighet_maa_ha_prefikset(ref: str) -> None:
    with pytest.raises(KoblingsFeil, match="DATASHEET_KOBLING_"):
        lag_kobling("postgres", ref, {ref: "postgresql+psycopg://a:b@h/d"})


def test_manglende_hemmelighet_og_ukjent_dialekt() -> None:
    with pytest.raises(KoblingsFeil, match="ikke satt"):
        lag_kobling("postgres", "DATASHEET_KOBLING_MANGLER", {})
    with pytest.raises(KoblingsFeil, match="ukjent dialekt"):
        lag_kobling("oracle", "DATASHEET_KOBLING_X", {"DATASHEET_KOBLING_X": "x"})


# --- Postgres mot demo-varehuset ---


@pytest.fixture(scope="module")
def pg(varehus_url: str) -> Iterator[PostgresKobling]:
    k = PostgresKobling(varehus_url)
    yield k
    k.lukk()


def _kjor(k: PostgresKobling, sql: str, parametre: dict[str, Any] | None = None, **valg: Any) -> Any:
    return k.kjor(
        sql,
        parametre or {},
        maks_rader=valg.get("maks_rader", 100),
        tidsavbrudd_s=valg.get("tidsavbrudd_s", 10),
        kjoring_id=KID,
    )


def test_postgres_kjorer_med_bundne_parametere(pg: PostgresKobling) -> None:
    r = _kjor(
        pg,
        "SELECT orgnr, navn FROM datasheet.virksomhet WHERE orgform = :orgform ORDER BY orgnr",
        {"orgform": "SA"},
    )
    assert r.kolonner == ["orgnr", "navn"]
    assert len(r.rader) == 3
    assert not r.avkortet
    assert r.sql_tekster == [
        "SELECT orgnr, navn FROM datasheet.virksomhet WHERE orgform = :orgform ORDER BY orgnr"
    ]


def test_postgres_radgrense_og_avkorting(pg: PostgresKobling) -> None:
    r = _kjor(pg, "SELECT fnr FROM datasheet.person", maks_rader=5)
    assert len(r.rader) == 5
    assert r.avkortet
    r = _kjor(pg, "SELECT fnr FROM datasheet.person LIMIT 5", maks_rader=5)
    assert len(r.rader) == 5
    assert not r.avkortet


def test_postgres_er_skrivebeskyttet_og_merket(pg: PostgresKobling) -> None:
    r = _kjor(
        pg,
        "SELECT current_setting('transaction_read_only') AS ro, current_setting('application_name') AS navn, current_setting('statement_timeout') AS t",
        tidsavbrudd_s=7,
    )
    assert r.rader == [("on", f"datasheet:{KID}", "7s")]


def test_postgres_tidsavbrudd(pg: PostgresKobling) -> None:
    with pytest.raises(Tidsavbrudd):
        _kjor(pg, "SELECT count(*) FROM generate_series(1, 500000000)", tidsavbrudd_s=0.2)
    # Koblingen virker etterpå, og tidsavbruddet gjaldt bare transaksjonen.
    assert _kjor(pg, "SELECT current_setting('statement_timeout')").rader == [("10s",)]


def test_postgres_feil_gir_koblingsfeil(pg: PostgresKobling) -> None:
    with pytest.raises(KoblingsFeil):
        _kjor(pg, "SELECT * FROM datasheet.finnes_ikke")


def test_postgres_nokler_som_matrise_og_injeksjon_er_bare_data(pg: PostgresKobling) -> None:
    fnr = [r[0] for r in _kjor(pg, "SELECT fnr FROM datasheet.person ORDER BY fnr LIMIT 3").rader]
    r = _kjor(
        pg,
        "SELECT fnr AS nokkel FROM datasheet.person WHERE fnr = ANY(:nokler) ORDER BY 1",
        {"nokler": [*fnr, "' OR '1'='1", "x'); DROP TABLE person; --"]},
    )
    assert [x[0] for x in r.rader] == fnr


def test_bolker_med_liten_bolkstorrelse(varehus_url: str) -> None:
    class SmaaBolker(PostgresKobling):
        nokkel_bolk = 2

    k = SmaaBolker(varehus_url)
    try:
        fnr = [r[0] for r in _kjor(k, "SELECT fnr FROM datasheet.person ORDER BY fnr LIMIT 5").rader]
        r = _kjor(k, "SELECT fnr AS nokkel FROM datasheet.person WHERE fnr = ANY(:nokler)", {"nokler": fnr})
        assert sorted(x[0] for x in r.rader) == fnr
        assert len(r.sql_tekster) == 3
        r = _kjor(
            k,
            "SELECT fnr AS nokkel FROM datasheet.person WHERE fnr = ANY(:nokler)",
            {"nokler": fnr},
            maks_rader=3,
        )
        assert len(r.rader) == 3 and r.avkortet
        assert len(r.sql_tekster) == 2  # stoppet etter andre bolk
    finally:
        k.lukk()


# --- Databricks, uten plattform ---


class FalskTilkobling:
    def __init__(self) -> None:
        self.sql: list[str] = []

    def execute(self, sql: Any, *_: Any) -> None:
        self.sql.append(str(sql))


def test_databricks_merker_og_setter_tidsavbrudd() -> None:
    k = DatabricksKobling("databricks://token:x@vert?http_path=/sql")
    conn = FalskTilkobling()
    k._start(conn, 12.7, KID)  # type: ignore[arg-type]
    assert conn.sql == ["SET STATEMENT_TIMEOUT = 12"]
    tekst, bundet = k._forbered("SELECT 1 AS x WHERE :a = 1", {"a": 1}, KID)
    assert tekst.startswith(f"/* datasheet kjoring_id={KID} */\n")
    assert bundet == {"a": 1}


def test_databricks_utvider_in_nokler_til_bundne_parametere() -> None:
    k = DatabricksKobling("databricks://x")
    tekst, bundet = k._forbered(
        "SELECT fnr AS nokkel FROM datasheet.person WHERE fnr IN (:nokler) AND x = :bruker",
        {"nokler": ["a", "b'; DROP TABLE x; --"], "bruker": "id-1"},
        KID,
    )
    assert "IN (:nokler_0, :nokler_1)" in tekst
    assert "DROP" not in tekst  # verdiene er bundet, ikke limt inn
    assert bundet == {"nokler_0": "a", "nokler_1": "b'; DROP TABLE x; --", "bruker": "id-1"}


def test_databricks_tom_nokkelliste() -> None:
    tekst, bundet = DatabricksKobling("databricks://x")._forbered(
        "SELECT fnr AS nokkel FROM t WHERE fnr IN (:nokler)", {"nokler": []}, KID
    )
    assert "FALSE" in tekst.upper()
    assert bundet == {}


def test_databricks_krever_in_form() -> None:
    with pytest.raises(KoblingsFeil, match="IN"):
        DatabricksKobling("databricks://x")._forbered(
            "SELECT 1 AS nokkel WHERE x = :nokler", {"nokler": ["a"]}, KID
        )


def test_databricks_deler_nokler_i_bolker() -> None:
    k = DatabricksKobling("databricks://x")
    bolker = k._bolker({"nokler": [str(i) for i in range(2500)], "aar": 2025})
    assert [len(b["nokler"]) for b in bolker] == [1000, 1000, 500]
    assert all(b["aar"] == 2025 for b in bolker)


def test_databricks_tidsavbrudd_gjenkjennes() -> None:
    k = DatabricksKobling("databricks://x")
    assert k._er_tidsavbrudd(DBAPIError("SELECT", {}, Exception("Query timed out after 30 seconds")))
    assert not k._er_tidsavbrudd(DBAPIError("SELECT", {}, Exception("TABLE_OR_VIEW_NOT_FOUND")))


# --- hemmeligheter i adressen havner aldri i feilmeldinger, loggen eller repr ---

TOKEN = "dapi0123456789abcdef0123456789abcdef"
DATABRICKS_URL = (
    f"databricks://token:{TOKEN}@adb-1.azuredatabricks.net?http_path=/sql/1.0/warehouses/x&catalog=k"
)


def _lag(dialekt: str, url: str) -> Any:
    return lag_kobling(dialekt, "DATASHEET_KOBLING_X", {"DATASHEET_KOBLING_X": url})


def test_token_ikke_i_repr_eller_adresse() -> None:
    k = _lag("databricks", DATABRICKS_URL)
    for tekst in (repr(k), str(k), repr(k.engine), str(k.engine.url), repr(k.engine.url)):
        assert TOKEN not in tekst
        assert "adb-1.azuredatabricks.net" in tekst or "DatabricksKobling" in tekst


@pytest.mark.parametrize(
    "url",
    [
        f"databricks:/token:{TOKEN}@vert",
        f"ikke en adresse {TOKEN}",
        f"databricks://token:{TOKEN}@vert:ikkeport?http_path=/x",
    ],
)
def test_adresse_som_ikke_kan_tolkes_viser_ikke_tokenet(url: str) -> None:
    with pytest.raises(KoblingsFeil) as e:
        k = _lag("databricks", url)
        k.engine  # noqa: B018  # noen feil kommer først når motoren lages
        k.kjor("SELECT 1", {}, maks_rader=1, tidsavbrudd_s=1, kjoring_id=KID)
    assert TOKEN not in str(e.value)
    assert e.value.__cause__ is None


@pytest.mark.parametrize("navn", ["access_token", "token", "client_secret", "password"])
def test_hemmelighet_i_sporrestrengen_avvises(navn: str) -> None:
    with pytest.raises(KoblingsFeil, match="spørrestrengen") as e:
        _lag("databricks", f"databricks://vert?http_path=/x&{navn}={TOKEN}")
    assert TOKEN not in str(e.value)


def test_passord_ikke_i_feilmelding_naar_tilkoblingen_feiler(caplog: pytest.LogCaptureFixture) -> None:
    passord = "hemmelig-passord-som-ikke-skal-lekke"
    k = _lag("postgres", f"postgresql+psycopg://datasheet_leser:{passord}@127.0.0.1:1/varehus")
    with caplog.at_level("DEBUG"), pytest.raises(KoblingsFeil) as e:
        k.kjor("SELECT 1", {}, maks_rader=1, tidsavbrudd_s=1, kjoring_id=KID)
    assert passord not in str(e.value)
    assert passord not in caplog.text
    assert e.value.__cause__ is None and e.value.__suppress_context__


class _Driverfeil(Exception):
    pass


@pytest.mark.parametrize("kodet", [TOKEN, f"token%3A{TOKEN}", "Bearer " + TOKEN])
def test_feil_fra_driveren_vaskes_for_tokenet(monkeypatch: pytest.MonkeyPatch, kodet: str) -> None:
    """Om driveren skulle ta med adressen eller tokenet i en feilmelding, både ved pålogging og som
    DBAPI-feil under kjøringen."""
    k = _lag("databricks", DATABRICKS_URL)

    def feiler(*_: Any, **__: Any) -> Any:
        raise _Driverfeil(f"kunne ikke koble til https://adb-1.azuredatabricks.net med {kodet}")

    monkeypatch.setattr(k.engine, "connect", feiler)
    with pytest.raises(KoblingsFeil) as e:
        k.kjor("SELECT 1", {}, maks_rader=1, tidsavbrudd_s=1, kjoring_id=KID)
    assert TOKEN not in str(e.value) and "***" in str(e.value)

    def dbapi_feil(*_: Any, **__: Any) -> Any:
        raise DBAPIError("SELECT 1", {}, _Driverfeil(f"401 Unauthorized for token {kodet}"))

    monkeypatch.setattr(k.engine, "connect", dbapi_feil)
    with pytest.raises(KoblingsFeil) as e:
        k.kjor("SELECT 1", {}, maks_rader=1, tidsavbrudd_s=1, kjoring_id=KID)
    assert TOKEN not in str(e.value)
    assert e.value.__cause__ is None
