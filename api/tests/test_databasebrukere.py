"""API-brukeren `datasheet_api` (B9): eier ingenting, kan lese katalogen og legge til i loggen,
men verken endre loggen, endre katalogen eller slå av triggerne."""

from __future__ import annotations

import hashlib
import uuid
from collections.abc import Iterator

import pytest
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import DBAPIError

from tests.test_migreringer import _versjon


@pytest.fixture(scope="module")
def eier(ny_metadatabase: str) -> Iterator[Engine]:
    e = create_engine(ny_metadatabase)
    yield e
    e.dispose()


@pytest.fixture(scope="module")
def api(api_db_url: str, eier: Engine) -> Iterator[Engine]:
    e = create_engine(api_db_url)
    yield e
    e.dispose()


@pytest.fixture(scope="module")
def versjon(eier: Engine) -> int:
    with eier.begin() as conn:
        return _versjon(conn, "publisert")


def _sett_inn(api: Engine, versjon: int) -> int:
    with api.begin() as conn:
        return conn.execute(
            text(
                "INSERT INTO kjoring (bruker_id, bruker, versjon_id, status, sql_hash, forrige_hash, hash) "
                "VALUES ('id', 'x', :v, 'ok', :s, :f, :h) RETURNING id"
            ),
            {
                "v": versjon,
                "s": hashlib.sha256(b"x").hexdigest(),
                "f": uuid.uuid4().hex * 2,
                "h": uuid.uuid4().hex * 2,
            },
        ).scalar_one()


def _nektet(api: Engine, sql: str, params: dict | None = None) -> str:
    with pytest.raises(DBAPIError) as e, api.begin() as conn:
        conn.execute(text(sql), params or {})
    return str(e.value.orig)


def test_api_er_ikke_eier_og_ikke_superbruker(api: Engine) -> None:
    with api.connect() as conn:
        rolle = conn.execute(
            text("SELECT rolsuper, rolcreaterole, rolbypassrls FROM pg_roles WHERE rolname = current_user")
        ).one()
        eiere = (
            conn.execute(text("SELECT DISTINCT tableowner FROM pg_tables WHERE schemaname = 'public'"))
            .scalars()
            .all()
        )
    assert tuple(rolle) == (False, False, False)
    assert "datasheet_api" not in eiere


def test_api_kan_lese_katalogen_og_legge_til_i_loggen(api: Engine, versjon: int) -> None:
    kid = _sett_inn(api, versjon)
    with api.connect() as conn:
        for tabell in ("sporring", "sporring_versjon", "parameter", "tilgang", "kobling", "kjoring"):
            conn.execute(text(f"SELECT count(*) FROM {tabell}")).scalar_one()  # noqa: S608
        assert conn.execute(text("SELECT count(*) FROM kjoring WHERE id = :i"), {"i": kid}).scalar_one() == 1


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE kjoring SET antall_rader = 0",
        "DELETE FROM kjoring",
        "TRUNCATE kjoring",
        "ALTER TABLE kjoring DISABLE TRIGGER kjoring_ingen_endring",
        "ALTER TABLE kjoring DISABLE TRIGGER ALL",
        "DROP TRIGGER kjoring_ingen_endring ON kjoring",
        "SET session_replication_role = replica",
        "DROP FUNCTION kjoring_bare_tillegg() CASCADE",
        "CREATE OR REPLACE FUNCTION kjoring_bare_tillegg() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RETURN NEW; END $$",
    ],
)
def test_api_kan_ikke_endre_loggen_eller_slaa_av_triggerne(api: Engine, versjon: int, sql: str) -> None:
    _sett_inn(api, versjon)
    melding = _nektet(api, sql)
    assert "permission denied" in melding or "must be owner" in melding, melding


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE sporring_versjon SET sql = 'SELECT 2'",
        "INSERT INTO sporring (navn, eier) VALUES ('x', 'y')",
        "DELETE FROM tilgang",
        "INSERT INTO tilgang (sporring_id, ad_gruppe) VALUES (1, 'alle')",
        "UPDATE kobling SET hemmelighet_ref = 'ANNEN'",
        "INSERT INTO avvik (kjoring_id, regel, alvorlighet) VALUES (1, 'x', 'lav')",
        "SELECT * FROM alembic_version",
        "CREATE TABLE ny (x int)",
    ],
)
def test_api_kan_ikke_endre_katalogen(api: Engine, sql: str) -> None:
    assert "permission denied" in _nektet(api, sql)
