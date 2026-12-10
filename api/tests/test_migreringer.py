"""Metadataskjemaet: migrering opp og ned, uforanderlig kjøringslogg og låste publiserte versjoner.

Testene kjører mot `DATASHEET_TEST_METADATA_URL` og tømmer databasen. Pek den aldri mot en
database med data du vil beholde.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Connection, Engine, create_engine, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError

ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"
TABELLER = {"kobling", "sporring", "sporring_versjon", "parameter", "tilgang", "kjoring", "avvik"}
NULLHASH = "0" * 64


def _alembic(url: str) -> Config:
    cfg = Config(str(ALEMBIC_INI))
    cfg.attributes["url"] = url
    return cfg


def _sorg_for_database(url: str) -> None:
    """Lager testdatabasen hvis den mangler (lokalt; i CI finnes den fra før)."""
    u = make_url(url)
    admin = create_engine(u.set(database="postgres"), isolation_level="AUTOCOMMIT")
    try:
        with admin.connect() as conn:
            finnes = conn.execute(
                text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": u.database}
            ).first()
            if not finnes:
                conn.exec_driver_sql(f'CREATE DATABASE "{u.database}"')
    finally:
        admin.dispose()


@pytest.fixture(scope="module")
def engine(metadata_url: str) -> Iterator[Engine]:
    _sorg_for_database(metadata_url)
    cfg = _alembic(metadata_url)
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    e = create_engine(metadata_url)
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
    _sorg_for_database(metadata_url)
    cfg = _alembic(metadata_url)
    e = create_engine(metadata_url)
    try:
        command.downgrade(cfg, "base")
        assert _tabeller(e) == set()

        command.upgrade(cfg, "head")
        assert _tabeller(e) == TABELLER
        assert {"kjoring_bare_tillegg", "sporring_versjon_laast", "parameter_laast"} <= _funksjoner(e)

        command.downgrade(cfg, "base")
        assert _tabeller(e) == set()
        assert not {"kjoring_bare_tillegg", "sporring_versjon_laast", "parameter_laast"} & _funksjoner(e)

        command.upgrade(cfg, "head")
        assert _tabeller(e) == TABELLER
    finally:
        e.dispose()


def test_kjoring_har_uuid_og_hashfelter(engine: Engine) -> None:
    kolonner = {k["name"]: k for k in inspect(engine).get_columns("kjoring")}
    assert str(kolonner["kjoring_id"]["type"]) == "UUID"
    assert {"forrige_hash", "hash", "parametre", "formaal", "antall_rader", "varighet_ms"} <= set(kolonner)
    assert "dataklasse" in {k["name"] for k in inspect(engine).get_columns("sporring_versjon")}


# --- hjelpere for testdata ---


def _versjon(conn: Connection, status: str = "utkast") -> int:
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
    return conn.execute(
        text(
            "INSERT INTO sporring_versjon (sporring_id, versjon, sql, kobling_id, status, dataklasse, "
            "opprettet_av, godkjent_av) VALUES (:s, 1, 'SELECT 1', :k, :st, 'intern', 'analytiker', "
            "CASE WHEN :st IN ('publisert', 'trukket') THEN 'dataansvarlig' END) RETURNING id"
        ),
        {"s": sporring, "k": kobling, "st": status},
    ).scalar_one()


def _kjoring(conn: Connection, versjon_id: int) -> int:
    return conn.execute(
        text(
            "INSERT INTO kjoring (bruker, versjon_id, parametre, formaal, antall_rader, varighet_ms, status, "
            "forrige_hash, hash) VALUES ('saksbehandler', :v, '{\"aar\": 2025}', 'sak 2026/123', 3, 41, 'ok', "
            ":f, :h) RETURNING id"
        ),
        {"v": versjon_id, "f": NULLHASH, "h": uuid.uuid4().hex * 2},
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
        "INSERT INTO kjoring (bruker, versjon_id, status, forrige_hash, hash) VALUES ('x', :v, 'ok', :f, 'abc')",
        {"v": versjon, "f": NULLHASH},
    )


# --- publiserte versjoner er låst ---


def test_utkast_kan_endres_og_slettes(engine: Engine) -> None:
    with engine.begin() as conn:
        v = _versjon(conn, "utkast")
        conn.execute(text("UPDATE sporring_versjon SET sql = 'SELECT 2' WHERE id = :v"), {"v": v})
        conn.execute(
            text("INSERT INTO parameter (versjon_id, navn, type) VALUES (:v, 'aar', 'tall')"), {"v": v}
        )
        conn.execute(text("DELETE FROM parameter WHERE versjon_id = :v"), {"v": v})
        conn.execute(text("DELETE FROM sporring_versjon WHERE id = :v"), {"v": v})


def test_publisert_versjon_er_laast(engine: Engine) -> None:
    with engine.begin() as conn:
        v = _versjon(conn, "publisert")
    assert "låst" in _feiler(engine, "UPDATE sporring_versjon SET sql = 'SELECT 2' WHERE id = :v", {"v": v})
    assert "låst" in _feiler(engine, "UPDATE sporring_versjon SET status = 'utkast' WHERE id = :v", {"v": v})
    assert "låst" in _feiler(engine, "DELETE FROM sporring_versjon WHERE id = :v", {"v": v})
    assert "låst" in _feiler(
        engine, "INSERT INTO parameter (versjon_id, navn, type) VALUES (:v, 'aar', 'tall')", {"v": v}
    )


def test_publisert_versjon_kan_trekkes_men_ikke_endres_etterpaa(engine: Engine) -> None:
    with engine.begin() as conn:
        v = _versjon(conn, "publisert")
        conn.execute(text("UPDATE sporring_versjon SET status = 'trukket' WHERE id = :v"), {"v": v})
    assert "låst" in _feiler(
        engine, "UPDATE sporring_versjon SET status = 'publisert' WHERE id = :v", {"v": v}
    )
    assert "låst" in _feiler(engine, "DELETE FROM sporring_versjon WHERE id = :v", {"v": v})


def test_trekking_kan_ikke_samtidig_endre_sql(engine: Engine) -> None:
    with engine.begin() as conn:
        v = _versjon(conn, "publisert")
    _feiler(
        engine, "UPDATE sporring_versjon SET status = 'trukket', sql = 'SELECT 2' WHERE id = :v", {"v": v}
    )


def test_publisering_krever_godkjenner(engine: Engine) -> None:
    with engine.begin() as conn:
        v = _versjon(conn, "til_godkjenning")
    _feiler(engine, "UPDATE sporring_versjon SET status = 'publisert' WHERE id = :v", {"v": v})
