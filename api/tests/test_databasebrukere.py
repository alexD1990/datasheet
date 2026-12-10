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
        "UPDATE kobling SET hemmelighet_ref = 'ANNEN'",
        "INSERT INTO kobling (navn, dialekt, hemmelighet_ref) VALUES ('x', 'postgres', 'DATASHEET_KOBLING_X')",
        "UPDATE sporring SET eier = 'meg'",
        "DELETE FROM sporring",
        "UPDATE tilgang SET sporring_id = 1",
        "UPDATE avvik SET regel = 'x'",
        "DELETE FROM avvik",
        "UPDATE godkjenning SET hendelse = 'godkjent'",
        "DELETE FROM styringslogg",
        "UPDATE overvaket_nokkel SET liste = 'x'",
        "SELECT * FROM alembic_version",
        "CREATE TABLE ny (x int)",
        "ALTER TABLE sporring_versjon DISABLE TRIGGER ALL",
    ],
)
def test_api_kan_ikke_endre_katalogen(api: Engine, sql: str) -> None:
    melding = _nektet(api, sql)
    assert "permission denied" in melding or "must be owner" in melding, melding


def test_api_kan_lage_utkast_men_ikke_endre_en_laast_versjon(api: Engine, versjon: int) -> None:
    """Fase 3: API-et skriver katalogen for admin-web, men triggerne (B9) gjelder fortsatt."""
    with api.begin() as conn:
        s = conn.execute(
            text("INSERT INTO sporring (navn, eier) VALUES (:n, 'a') RETURNING id"),
            {"n": f"s-{uuid.uuid4()}"},
        ).scalar_one()
        conn.execute(text("UPDATE sporring SET beskrivelse = 'ny' WHERE id = :s"), {"s": s})
        conn.execute(
            text("INSERT INTO tilgang (sporring_id, ad_gruppe, visningsnavn) VALUES (:s, 'g', 'Gruppe')"),
            {"s": s},
        )
        conn.execute(text("UPDATE tilgang SET maks_rader = 5 WHERE sporring_id = :s"), {"s": s})
        conn.execute(text("DELETE FROM tilgang WHERE sporring_id = :s"), {"s": s})
    melding = _nektet(api, "UPDATE sporring_versjon SET sql = 'SELECT 2' WHERE id = :v", {"v": versjon})
    assert "låst" in melding
