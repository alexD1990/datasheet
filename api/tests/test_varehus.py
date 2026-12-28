"""Demo-varehuset og lesebrukeren (B1).

Kjører mot `DATASHEET_TEST_VAREHUS_URL`, logget inn som `datasheet_leser`. Lesebrukeren skal bare
kunne lese views i skjemaet `datasheet`, og ikke kunne skrive noe sted.
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import DBAPIError

VIEWS = {"person", "virksomhet", "konto_eier", "rolle", "familie"}


@pytest.fixture(scope="module")
def leser(varehus_url: str) -> Iterator[Engine]:
    e = create_engine(varehus_url)
    yield e
    e.dispose()


def _mod11(siffer: str, vekter: tuple[int, ...]) -> int | None:
    k = 11 - sum(int(s) * v for s, v in zip(siffer, vekter, strict=False)) % 11
    return 0 if k == 11 else None if k == 10 else k


def _nektet(leser: Engine, sql: str, les_skriv: bool = True) -> str:
    """Kjører sql og forventer at databasen avviser den. Slår av skrivebeskyttelsen i transaksjonen
    først, slik at det er rettighetene som stopper skrivingen og ikke bare standardinnstillingen."""
    with pytest.raises(DBAPIError) as e, leser.begin() as conn:
        if les_skriv:
            conn.execute(text("SET TRANSACTION READ WRITE"))
        conn.execute(text(sql))
    return str(e.value.orig)


# --- kan lese datasheet ---


def test_leser_alle_views_i_datasheet(leser: Engine) -> None:
    with leser.connect() as conn:
        views = {
            r[0]
            for r in conn.execute(
                text("SELECT table_name FROM information_schema.tables WHERE table_schema = 'datasheet'")
            )
        }
        assert views == VIEWS
        for view in VIEWS:
            assert conn.execute(text(f"SELECT count(*) FROM datasheet.{view}")).scalar_one() > 0  # noqa: S608


def test_fodselsnumre_er_syntetiske_etter_tenor(leser: Engine) -> None:
    with leser.connect() as conn:
        fnr = [r[0] for r in conn.execute(text("SELECT fnr FROM datasheet.person"))]
    assert fnr
    for nr in fnr:
        assert 81 <= int(nr[2:4]) <= 92, f"{nr} følger ikke Tenor-konvensjonen (måned + 80)"
        assert _mod11(nr[:9], (3, 7, 6, 1, 8, 9, 4, 5, 2)) == int(nr[9])
        assert _mod11(nr[:10], (5, 4, 3, 2, 7, 6, 5, 4, 3, 2)) == int(nr[10])


def test_orgnr_og_kontonr_har_gyldig_mod11(leser: Engine) -> None:
    with leser.connect() as conn:
        orgnr = [r[0] for r in conn.execute(text("SELECT orgnr FROM datasheet.virksomhet"))]
        kontonr = [r[0] for r in conn.execute(text("SELECT DISTINCT kontonummer FROM datasheet.konto_eier"))]
    assert all(_mod11(n[:8], (3, 2, 7, 6, 5, 4, 3, 2)) == int(n[8]) for n in orgnr)
    assert all(_mod11(n[:10], (5, 4, 3, 2, 7, 6, 5, 4, 3, 2)) == int(n[10]) for n in kontonr)


def test_parametre_bindes_med_any(leser: Engine) -> None:
    """Konvensjonen for berikelse i Postgres: `= ANY(:nokler)` med bundet liste."""
    with leser.connect() as conn:
        noen = [r[0] for r in conn.execute(text("SELECT fnr FROM datasheet.person ORDER BY fnr LIMIT 3"))]
        rader = conn.execute(
            text("SELECT fnr AS nokkel, etternavn FROM datasheet.person WHERE fnr = ANY(:nokler)"),
            {"nokler": [*noen, "' OR 1=1 --"]},
        ).all()
    assert sorted(r.nokkel for r in rader) == noen


# --- kan ikke lese utenfor datasheet ---


@pytest.mark.parametrize(
    "tabell", ["person", "virksomhet", "konto", "konto_eier", "rolle", "person_relasjon"]
)
def test_kan_ikke_lese_tabellene_i_public(leser: Engine, tabell: str) -> None:
    melding = _nektet(leser, f"SELECT * FROM public.{tabell} LIMIT 1", les_skriv=False)
    assert "permission denied" in melding


def test_ser_ingen_tabeller_utenfor_datasheet(leser: Engine) -> None:
    with leser.connect() as conn:
        skjemaer = {
            r[0]
            for r in conn.execute(
                text(
                    "SELECT DISTINCT table_schema FROM information_schema.tables "
                    "WHERE table_schema NOT IN ('pg_catalog', 'information_schema')"
                )
            )
        }
    assert skjemaer == {"datasheet", "offentlig", "bilverksted", "nettbutikk", "bank_kreditt"}


# --- kan ikke skrive ---


def test_standard_er_skrivebeskyttet(leser: Engine) -> None:
    melding = _nektet(leser, "CREATE TEMP TABLE t (x int)", les_skriv=False)
    assert "read-only" in melding


@pytest.mark.parametrize(
    "sql",
    [
        "INSERT INTO datasheet.person (fnr, fornavn, etternavn, fodselsdato) "
        "VALUES ('01810112345', 'X', 'Y', '2001-01-01')",
        "UPDATE datasheet.person SET etternavn = 'X'",
        "DELETE FROM datasheet.person",
        "INSERT INTO public.person (fnr, fornavn, etternavn, fodselsdato) "
        "VALUES ('01810112345', 'X', 'Y', '2001-01-01')",
        "UPDATE public.konto SET bank = 'X'",
        "DELETE FROM public.rolle",
        "TRUNCATE public.person_relasjon",
        "CREATE TABLE datasheet.ny (x int)",
        "CREATE TABLE public.ny (x int)",
        "CREATE VIEW datasheet.alle_kontoer AS SELECT * FROM public.konto",
        "CREATE TEMP TABLE t (x int)",
        "DROP VIEW datasheet.person",
        "CREATE SCHEMA eget",
    ],
)
def test_kan_ikke_skrive(leser: Engine, sql: str) -> None:
    melding = _nektet(leser, sql)
    assert "permission denied" in melding or "must be owner" in melding, melding
