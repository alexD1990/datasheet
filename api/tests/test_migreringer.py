"""Metadataskjemaet: migrering opp og ned, uforanderlig kjøringslogg og låste publiserte versjoner.

Testene kjører mot `DATASHEET_TEST_METADATA_URL` og tømmer databasen. Pek den aldri mot en
database med data du vil beholde.
"""

from __future__ import annotations

import hashlib
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Connection, Engine, create_engine, inspect, text
from sqlalchemy.exc import DBAPIError

ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"
TABELLER = {
    "kobling",
    "sporring",
    "sporring_versjon",
    "parameter",
    "tilgang",
    "kjoring",
    "avvik",
    "godkjenning",
    "styringslogg",
    "overvaket_nokkel",
    "logg_periode",
    "versjon_bidragsyter",
}
NULLHASH = "0" * 64
SQLHASH = hashlib.sha256(b"SELECT 1").hexdigest()


def _alembic(url: str) -> Config:
    cfg = Config(str(ALEMBIC_INI))
    cfg.attributes["url"] = url
    return cfg


@pytest.fixture(scope="module")
def engine(ny_metadatabase: str) -> Iterator[Engine]:
    e = create_engine(ny_metadatabase)
    yield e
    e.dispose()


def _tabeller(e: Engine) -> set[str]:
    return set(inspect(e).get_table_names()) - {"alembic_version"}


def _funksjoner(e: Engine) -> set[str]:
    with e.connect() as conn:
        rader = conn.execute(
            text(
                "SELECT proname FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace WHERE nspname = 'public'"
            )
        )
        return {r[0] for r in rader}


def test_migrering_opp_og_ned(metadata_url: str) -> None:
    cfg = _alembic(metadata_url)
    e = create_engine(metadata_url)
    try:
        command.downgrade(cfg, "base")
        assert _tabeller(e) == set()

        command.upgrade(cfg, "head")
        assert _tabeller(e) == TABELLER
        assert {
            "kjoring_bare_tillegg",
            "sporring_versjon_laast",
            "parameter_laast",
            "bare_tillegg",
            "avvik_behandling",
        } <= _funksjoner(e)

        command.downgrade(cfg, "base")
        assert _tabeller(e) == set()
        assert not {
            "kjoring_bare_tillegg",
            "sporring_versjon_laast",
            "parameter_laast",
            "bare_tillegg",
        } & _funksjoner(e)

        command.upgrade(cfg, "head")
        assert _tabeller(e) == TABELLER
    finally:
        e.dispose()


def test_kjoring_har_uuid_og_hashfelter(engine: Engine) -> None:
    kolonner = {k["name"]: k for k in inspect(engine).get_columns("kjoring")}
    assert str(kolonner["kjoring_id"]["type"]) == "UUID"
    assert {"forrige_hash", "hash", "sql_hash", "parametre", "formaal", "antall_rader", "varighet_ms"} <= set(
        kolonner
    )
    assert "dataklasse" in {k["name"] for k in inspect(engine).get_columns("sporring_versjon")}


# --- hjelpere for testdata ---


OVERGANGER = {
    "til_godkjenning": ["UPDATE sporring_versjon SET status = 'til_godkjenning' WHERE id = :v"],
    "publisert": [
        "UPDATE sporring_versjon SET status = 'til_godkjenning' WHERE id = :v",
        "UPDATE sporring_versjon SET status = 'publisert', godkjent_av = 'dataansvarlig', godkjent = now() "
        "WHERE id = :v",
    ],
}
OVERGANGER["trukket"] = [
    *OVERGANGER["publisert"],
    "UPDATE sporring_versjon SET status = 'trukket' WHERE id = :v",
]


def _versjon(conn: Connection, status: str = "utkast") -> int:
    """Lager et utkast og fører det gjennom de lovlige overgangene fram til `status`."""
    navn = f"test-{uuid.uuid4().hex[:8]}"
    kobling = conn.execute(
        text(
            "INSERT INTO kobling (navn, dialekt, hemmelighet_ref) VALUES (:n, 'postgres', 'VAREHUS_URL') RETURNING id"
        ),
        {"n": navn},
    ).scalar_one()
    sporring = conn.execute(
        text("INSERT INTO sporring (navn, eier) VALUES (:n, 'analytiker') RETURNING id"), {"n": navn}
    ).scalar_one()
    v = conn.execute(
        text(
            "INSERT INTO sporring_versjon (sporring_id, versjon, sql, kobling_id, dataklasse, opprettet_av) "
            "VALUES (:s, 1, 'SELECT 1', :k, 'intern', 'analytiker') RETURNING id"
        ),
        {"s": sporring, "k": kobling},
    ).scalar_one()
    conn.execute(text("INSERT INTO parameter (versjon_id, navn, type) VALUES (:v, 'aar', 'tall')"), {"v": v})
    for sql in OVERGANGER.get(status, []):
        conn.execute(text(sql), {"v": v})
    return v


def _kjoring(conn: Connection, versjon_id: int, forrige: str | None = None) -> int:
    return conn.execute(
        text(
            "INSERT INTO kjoring (bruker_id, bruker, versjon_id, parametre, formaal, antall_rader, varighet_ms, "
            "status, sql_hash, forrige_hash, hash) VALUES ('1b2c3d4e', 'saksbehandler', :v, '{\"aar\": 2025}', 'sak 2026/123', 3, 41, "
            "'ok', :s, :f, :h) RETURNING id"
        ),
        {"v": versjon_id, "s": SQLHASH, "f": forrige or uuid.uuid4().hex * 2, "h": uuid.uuid4().hex * 2},
    ).scalar_one()


def _feiler(engine: Engine, sql: str, params: dict | None = None) -> str:
    with pytest.raises(DBAPIError) as e, engine.begin() as conn:
        conn.execute(text(sql), params or {})
    return str(e.value.orig)


# --- revisjonsloggen kan ikke endres ---


@pytest.fixture
def kjoring_id(engine: Engine) -> int:
    with engine.begin() as conn:
        return _kjoring(conn, _versjon(conn, "publisert"))


def test_kjoring_kan_legges_til(engine: Engine, kjoring_id: int) -> None:
    with engine.connect() as conn:
        rad = conn.execute(
            text("SELECT kjoring_id, status FROM kjoring WHERE id = :i"), {"i": kjoring_id}
        ).one()
    assert isinstance(rad.kjoring_id, uuid.UUID)
    assert rad.status == "ok"


def test_kjoring_kan_ikke_endres(engine: Engine, kjoring_id: int) -> None:
    melding = _feiler(engine, "UPDATE kjoring SET antall_rader = 0 WHERE id = :i", {"i": kjoring_id})
    assert "bare tillegg" in melding


def test_kjoring_kan_ikke_slettes(engine: Engine, kjoring_id: int) -> None:
    assert "bare tillegg" in _feiler(engine, "DELETE FROM kjoring WHERE id = :i", {"i": kjoring_id})
    assert "bare tillegg" in _feiler(engine, "DELETE FROM kjoring")


def test_kjoring_kan_ikke_tommes(engine: Engine, kjoring_id: int) -> None:
    assert "bare tillegg" in _feiler(engine, "TRUNCATE kjoring CASCADE")


def test_kjoring_avviser_ugyldig_hash(engine: Engine) -> None:
    with engine.begin() as conn:
        versjon = _versjon(conn, "publisert")
    _feiler(
        engine,
        "INSERT INTO kjoring (bruker_id, bruker, versjon_id, status, sql_hash, forrige_hash, hash) "
        "VALUES ('x', 'x', :v, 'ok', :s, :f, 'abc')",
        {"v": versjon, "s": SQLHASH, "f": NULLHASH},
    )


def test_kjoring_krever_gyldig_sql_hash(engine: Engine) -> None:
    with engine.begin() as conn:
        versjon = _versjon(conn, "publisert")
    sql = (
        "INSERT INTO kjoring (bruker_id, bruker, versjon_id, status, sql_hash, forrige_hash, hash) "
        "VALUES ('x', 'x', :v, 'ok', :s, :f, :h)"
    )
    assert "sql_hash" in _feiler(engine, sql, {"v": versjon, "s": None, "f": "1" * 64, "h": "2" * 64})
    _feiler(engine, sql, {"v": versjon, "s": "SELECT 1", "f": "1" * 64, "h": "2" * 64})


def test_kjeden_kan_ikke_forgrene_seg(engine: Engine) -> None:
    forrige = uuid.uuid4().hex * 2
    with engine.begin() as conn:
        versjon = _versjon(conn, "publisert")
        _kjoring(conn, versjon, forrige=forrige)
    melding = _feiler(
        engine,
        "INSERT INTO kjoring (bruker_id, bruker, versjon_id, status, sql_hash, forrige_hash, hash) "
        "VALUES ('x', 'x', :v, 'ok', :s, :f, :h)",
        {"v": versjon, "s": SQLHASH, "f": forrige, "h": uuid.uuid4().hex * 2},
    )
    assert "forrige_hash" in melding


# --- versjoner er låst når de ikke lenger er utkast (B9) ---


def test_utkast_kan_endres_og_slettes(engine: Engine) -> None:
    with engine.begin() as conn:
        v = _versjon(conn, "utkast")
        conn.execute(
            text("UPDATE sporring_versjon SET sql = 'SELECT 2', dataklasse = 'x' WHERE id = :v"), {"v": v}
        )
        conn.execute(
            text("INSERT INTO parameter (versjon_id, navn, type) VALUES (:v, 'maaned', 'tall')"), {"v": v}
        )
        conn.execute(text("DELETE FROM parameter WHERE versjon_id = :v"), {"v": v})
        conn.execute(text("DELETE FROM sporring_versjon WHERE id = :v"), {"v": v})


def test_lovlige_overganger(engine: Engine) -> None:
    with engine.begin() as conn:
        v = _versjon(conn, "til_godkjenning")
        conn.execute(text("UPDATE sporring_versjon SET status = 'utkast' WHERE id = :v"), {"v": v})  # avvist
        conn.execute(text("UPDATE sporring_versjon SET sql = 'SELECT 3' WHERE id = :v"), {"v": v})
        for sql in OVERGANGER["trukket"]:
            conn.execute(text(sql), {"v": v})
        status = conn.execute(
            text("SELECT status FROM sporring_versjon WHERE id = :v"), {"v": v}
        ).scalar_one()
    assert status == "trukket"


def test_ny_versjon_maa_vaere_utkast(engine: Engine) -> None:
    with engine.begin() as conn:
        v = _versjon(conn, "utkast")
        rad = conn.execute(
            text("SELECT sporring_id, kobling_id FROM sporring_versjon WHERE id = :v"), {"v": v}
        ).one()
    for status in ("til_godkjenning", "publisert"):
        melding = _feiler(
            engine,
            "INSERT INTO sporring_versjon (sporring_id, versjon, sql, kobling_id, status, dataklasse, "
            "opprettet_av, godkjent_av, godkjent) VALUES (:s, 2, 'SELECT 1', :k, :st, 'intern', 'analytiker', "
            "'dataansvarlig', now())",
            {"s": rad.sporring_id, "k": rad.kobling_id, "st": status},
        )
        assert "utkast" in melding


@pytest.mark.parametrize("status", ["til_godkjenning", "publisert", "trukket"])
@pytest.mark.parametrize(
    "endring",
    [
        "sql = 'SELECT 2'",
        "kobling_id = kobling_id + 0 + 1",
        "inn_nokkeltype = 'fnr'",
        "dataklasse = 'hemmelig'",
    ],
)
def test_laast_versjon_kan_ikke_endres(engine: Engine, status: str, endring: str) -> None:
    with engine.begin() as conn:
        v = _versjon(conn, status)
    assert "låst" in _feiler(engine, f"UPDATE sporring_versjon SET {endring} WHERE id = :v", {"v": v})


@pytest.mark.parametrize("status", ["til_godkjenning", "publisert", "trukket"])
def test_laast_versjon_kan_ikke_slettes_og_parametere_er_laast(engine: Engine, status: str) -> None:
    with engine.begin() as conn:
        v = _versjon(conn, status)
    assert "låst" in _feiler(engine, "DELETE FROM sporring_versjon WHERE id = :v", {"v": v})
    assert "låst" in _feiler(
        engine, "INSERT INTO parameter (versjon_id, navn, type) VALUES (:v, 'x', 'tall')", {"v": v}
    )
    assert "låst" in _feiler(engine, "UPDATE parameter SET type = 'tekst' WHERE versjon_id = :v", {"v": v})
    assert "låst" in _feiler(engine, "DELETE FROM parameter WHERE versjon_id = :v", {"v": v})


@pytest.mark.parametrize(
    ("fra", "til"),
    [
        ("utkast", "publisert"),
        ("utkast", "trukket"),
        ("til_godkjenning", "trukket"),
        ("publisert", "utkast"),
        ("publisert", "til_godkjenning"),
        ("trukket", "publisert"),
        ("trukket", "utkast"),
    ],
)
def test_ulovlige_overganger(engine: Engine, fra: str, til: str) -> None:
    with engine.begin() as conn:
        v = _versjon(conn, fra)
    _feiler(
        engine,
        "UPDATE sporring_versjon SET status = :til, godkjent_av = coalesce(godkjent_av, 'dataansvarlig'), "
        "godkjent = coalesce(godkjent, now()) WHERE id = :v",
        {"v": v, "til": til},
    )


def test_kan_ikke_endre_sql_og_publisere_i_samme_update(engine: Engine) -> None:
    with engine.begin() as conn:
        v = _versjon(conn, "til_godkjenning")
    melding = _feiler(
        engine,
        "UPDATE sporring_versjon SET status = 'publisert', godkjent_av = 'dataansvarlig', godkjent = now(), "
        "sql = 'SELECT * FROM hemmelig' WHERE id = :v",
        {"v": v},
    )
    assert "bare endre status og godkjenning" in melding


def test_kan_ikke_sende_til_godkjenning_og_endre_sql_samtidig(engine: Engine) -> None:
    with engine.begin() as conn:
        v = _versjon(conn, "utkast")
    _feiler(
        engine,
        "UPDATE sporring_versjon SET status = 'til_godkjenning', sql = 'SELECT 2' WHERE id = :v",
        {"v": v},
    )


def test_trekking_kan_ikke_samtidig_endre_sql_eller_godkjenner(engine: Engine) -> None:
    with engine.begin() as conn:
        v = _versjon(conn, "publisert")
    _feiler(
        engine, "UPDATE sporring_versjon SET status = 'trukket', sql = 'SELECT 2' WHERE id = :v", {"v": v}
    )
    _feiler(
        engine,
        "UPDATE sporring_versjon SET status = 'trukket', godkjent_av = 'en-annen' WHERE id = :v",
        {"v": v},
    )


def test_ingen_kan_godkjenne_sin_egen_versjon(engine: Engine) -> None:
    with engine.begin() as conn:
        v = _versjon(conn, "til_godkjenning")
    melding = _feiler(
        engine,
        "UPDATE sporring_versjon SET status = 'publisert', godkjent_av = 'analytiker', godkjent = now() WHERE id = :v",
        {"v": v},
    )
    assert "fireøyneprinsippet" in melding


def test_publisering_krever_godkjenner(engine: Engine) -> None:
    with engine.begin() as conn:
        v = _versjon(conn, "til_godkjenning")
    _feiler(engine, "UPDATE sporring_versjon SET status = 'publisert' WHERE id = :v", {"v": v})


def test_utkast_kan_ikke_vaere_godkjent(engine: Engine) -> None:
    with engine.begin() as conn:
        v = _versjon(conn, "utkast")
    _feiler(engine, "UPDATE sporring_versjon SET godkjent_av = 'dataansvarlig' WHERE id = :v", {"v": v})
    _feiler(
        engine,
        "UPDATE sporring_versjon SET status = 'til_godkjenning', godkjent_av = 'dataansvarlig' WHERE id = :v",
        {"v": v},
    )


# --- fase 3: godkjenningshendelser, styringslogg og avvik (0005) ---


def test_godkjenning_er_bare_tillegg_og_avvisning_krever_begrunnelse(engine: Engine) -> None:
    with engine.begin() as conn:
        v = _versjon(conn, "til_godkjenning")
        gid = conn.execute(
            text(
                "INSERT INTO godkjenning (versjon_id, hendelse, bruker_id, bruker) "
                "VALUES (:v, 'sendt', 'a', 'a') RETURNING id"
            ),
            {"v": v},
        ).scalar_one()
    assert "bare tillegg" in _feiler(
        engine, "UPDATE godkjenning SET hendelse = 'godkjent' WHERE id = :i", {"i": gid}
    )
    assert "bare tillegg" in _feiler(engine, "DELETE FROM godkjenning WHERE id = :i", {"i": gid})
    assert "bare tillegg" in _feiler(engine, "TRUNCATE godkjenning")
    for begrunnelse in (None, "  "):
        assert "avvisning_har_begrunnelse" in _feiler(
            engine,
            "INSERT INTO godkjenning (versjon_id, hendelse, bruker_id, bruker, begrunnelse) "
            "VALUES (:v, 'avvist', 'b', 'b', :g)",
            {"v": v, "g": begrunnelse},
        )


def test_styringslogg_er_bare_tillegg(engine: Engine) -> None:
    with engine.begin() as conn:
        sid = conn.execute(
            text(
                "INSERT INTO styringslogg (bruker_id, bruker, handling, hash_versjon, forrige_hash, hash) "
                "VALUES ('d', 'd', 'logg_sok', 3, :f, :h) RETURNING id"
            ),
            {"f": NULLHASH, "h": "a" * 64},
        ).scalar_one()
    assert "bare tillegg" in _feiler(engine, "UPDATE styringslogg SET bruker = 'x' WHERE id = :i", {"i": sid})
    assert "bare tillegg" in _feiler(engine, "DELETE FROM styringslogg")
    assert "gyldig_handling" in _feiler(
        engine,
        "INSERT INTO styringslogg (bruker_id, bruker, handling, hash_versjon, forrige_hash, hash) "
        "VALUES ('d', 'd', 'noe_annet', 3, :f, :h)",
        {"f": "1" * 64, "h": "2" * 64},
    )


def test_avvik_kan_bare_behandles_en_gang_og_ikke_slettes(engine: Engine) -> None:
    with engine.begin() as conn:
        k = _kjoring(conn, _versjon(conn, "publisert"))
        aid = conn.execute(
            text(
                "INSERT INTO avvik (kjoring_id, regel, alvorlighet) VALUES (:k, 'utenfor_arbeidstid', 'lav') RETURNING id"
            ),
            {"k": k},
        ).scalar_one()
    assert "bare behandlingen" in _feiler(engine, "UPDATE avvik SET regel = 'x' WHERE id = :i", {"i": aid})
    assert "bare behandlingen" in _feiler(
        engine, "UPDATE avvik SET behandlet_kommentar = 'x' WHERE id = :i", {"i": aid}
    )
    assert "kan ikke slettes" in _feiler(engine, "DELETE FROM avvik WHERE id = :i", {"i": aid})
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE avvik SET behandlet_av = 'd', behandlet = now(), behandlet_kommentar = 'ok' WHERE id = :i"
            ),
            {"i": aid},
        )
    assert "allerede behandlet" in _feiler(
        engine, "UPDATE avvik SET behandlet_av = 'e', behandlet = now() WHERE id = :i", {"i": aid}
    )
    assert "avvik_en_per_regel" in _feiler(
        engine,
        "INSERT INTO avvik (kjoring_id, regel, alvorlighet) VALUES (:k, 'utenfor_arbeidstid', 'lav')",
        {"k": k},
    )


def test_tilgang_har_visningsnavn_og_kjoring_har_testmerke(engine: Engine) -> None:
    kolonner = {t: {c["name"]: c for c in inspect(engine).get_columns(t)} for t in ("tilgang", "kjoring")}
    assert kolonner["tilgang"]["visningsnavn"]["nullable"] is False
    assert kolonner["kjoring"]["test"]["nullable"] is False
