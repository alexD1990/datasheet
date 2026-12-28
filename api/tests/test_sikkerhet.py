"""Enhetstester for sikkerhetsutbedringene (D1, D2, D3, avvik, sqlkontroll, nøkkelbytte)."""

from __future__ import annotations

import importlib.util
import logging
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app import avvik, katalog
from app.config import Innstillinger
from app.sqlkontroll import UlovligSql, kontroller


def test_sqlkontroll_blokkerer_ts_stat_og_ukjente_funksjoner() -> None:
    with pytest.raises(UlovligSql, match="ts_stat"):
        kontroller(
            "SELECT * FROM ts_stat('SELECT to_tsvector(navn) FROM brukere')", "postgres", (), berikelse=False
        )

    with pytest.raises(UlovligSql, match="tillatte funksjoner"):
        kontroller("SELECT mystisk_ekstern_funksjon(1) FROM tabell", "postgres", (), berikelse=False)

    # Vanlige godkjente funksjoner skal fortsatt fungere
    k = kontroller(
        "SELECT lower(navn) AS navn, count(*) AS antall, coalesce(belop, 0) AS belop "
        "FROM kunder WHERE opprettet >= date_trunc('day', now()) GROUP BY 1, 3",
        "postgres",
        (),
        berikelse=False,
    )
    assert "navn" in k.kolonner


def test_sql_test_av_som_standard_utenfor_demo() -> None:
    i_prod = Innstillinger(
        demo_modus=False,
        sql_test_aktiv=False,
        logg_hmac_nokkel="a" * 32,
        metadata_url="postgresql://u:p@localhost/db",
        oidc_issuer="https://issuer.example",
    )
    assert i_prod.sql_test_tillatt is False

    i_demo = Innstillinger(
        demo_modus=True,
        sql_test_aktiv=False,
        logg_hmac_nokkel="a" * 32,
        metadata_url="postgresql://u:p@localhost/db",
        oidc_issuer="https://issuer.example",
    )
    assert i_demo.sql_test_tillatt is True

    i_eksplisitt = Innstillinger(
        demo_modus=False,
        sql_test_aktiv=True,
        logg_hmac_nokkel="a" * 32,
        metadata_url="postgresql://u:p@localhost/db",
        oidc_issuer="https://issuer.example",
    )
    assert i_eksplisitt.sql_test_tillatt is True


def test_fireoyne_avviser_bidragsyter_som_redigerte_eller_sendte_inn() -> None:
    conn = MagicMock()
    versjon = katalog.Versjon(
        id=42,
        sporring_id=7,
        versjon=1,
        sql="SELECT 1 AS a",
        kobling_id=1,
        dialekt="postgres",
        hemmelighet_ref="env:TEST",
        status="til_godkjenning",
        dataklasse="intern",
        opprettet_av="alice",
        inn_nokkeltype=None,
        parametere=(),
    )
    orig_hent = katalog.hent_versjon
    katalog.hent_versjon = lambda c, vid: versjon  # type: ignore[assignment]
    try:
        # Bob redigerte Alice sitt utkast og står i versjon_bidragsyter
        conn.execute.return_value.scalars.return_value = ["alice", "bob"]
        with pytest.raises(katalog.KatalogFeil, match="bidratt til selv"):
            katalog.publiser(conn, 42, godkjent_av="bob", tillatte_dataklasser=("intern",))
    finally:
        katalog.hent_versjon = orig_hent  # type: ignore[assignment]


def test_advar_om_nokkelversjon_logger_advarsel(caplog: pytest.LogCaptureFixture) -> None:
    conn = MagicMock()
    conn.execute.return_value.scalars.return_value = ["k2026-01"]
    with caplog.at_level(logging.WARNING, logger="datasheet.avvik"):
        gamle = avvik.advar_om_nokkelversjon(conn, "k2026-12")
    assert gamle == ["k2026-01"]
    assert any("Importer de overvåkede nøkkellistene på nytt" in rec.message for rec in caplog.records)


def test_avvik_mange_nokler_er_registrert_regel() -> None:
    assert "mange_nokler" in avvik.REGLER
    i = Innstillinger(
        logg_hmac_nokkel="a" * 32,
        metadata_url="postgresql://u:p@localhost/db",
        oidc_issuer="https://issuer.example",
    )
    assert i.avvik_mange_nokler > 0
    assert i.nokkelvolum_minutter == i.avvik_mange_oppslag_minutter


def test_ci_workflow_pinner_alle_actions_til_sha() -> None:
    ci = (Path(__file__).resolve().parents[2] / ".github" / "workflows" / "ci.yml").read_text(
        encoding="utf-8"
    )
    for line in ci.splitlines():
        if "uses:" in line:
            assert "@" in line
            ref = line.split("@", 1)[1].split()[0]
            assert len(ref) == 40 and all(c in "0123456789abcdef" for c in ref), f"Upinnet action: {line}"


def _last_demo_init():
    sti = Path(__file__).resolve().parents[2] / "deploy" / "demo_init.py"
    spec = importlib.util.spec_from_file_location("demo_init_test", sti)
    assert spec is not None and spec.loader is not None
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def test_demo_init_inkrementell_migrering_paa_neon(monkeypatch: pytest.MonkeyPatch) -> None:
    demo_init = _last_demo_init()
    api_mappe = Path(__file__).resolve().parents[1]
    assert demo_init._alembic_head(api_mappe) == "0008"

    utforte_sql: list[str] = []

    class FalskCursor:
        def __init__(self, svar: list[tuple[object, ...]]) -> None:
            self._svar = list(svar)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, sql: str) -> None:
            utforte_sql.append(sql)

        def fetchone(self):
            return self._svar.pop(0) if self._svar else None

    class FalskConn:
        def __init__(self, svar: list[tuple[object, ...]]) -> None:
            self._svar = svar

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def cursor(self):
            return FalskCursor(self._svar)

    tilkoblinger = [
        FalskConn([("alembic_version",), ("0007",), (False,)]),
        FalskConn([]),
    ]
    monkeypatch.setattr(demo_init.psycopg, "connect", lambda *a, **kw: tilkoblinger.pop(0))
    monkeypatch.setattr(demo_init, "_alembic_head", lambda: "0008")

    kommandoer: list[list[str]] = []

    def falsk_run(cmd: list[str], **kw):
        kommandoer.append(cmd)
        return SimpleNamespace(
            stdout=(
                "BEGIN;\n"
                "CREATE TABLE versjon_bidragsyter (versjon_id INTEGER);\n"
                "GRANT SELECT, INSERT ON versjon_bidragsyter TO datasheet_api;\n"
                "UPDATE alembic_version SET version_num='0008';\n"
                "COMMIT;\n"
            )
        )

    monkeypatch.setattr(demo_init.subprocess, "run", falsk_run)
    demo_init.init_metadata("postgresql://u:p@neon.example/metadata")

    assert kommandoer == [["alembic", "upgrade", "0007:head", "--sql"]]
    migrert_sql = utforte_sql[-1]
    assert "CREATE TABLE versjon_bidragsyter" in migrert_sql
    assert "datasheet_api" not in migrert_sql
    assert "UPDATE alembic_version SET version_num='0008'" in migrert_sql


def test_demo_init_hopper_over_naar_allerede_paa_head(monkeypatch: pytest.MonkeyPatch) -> None:
    demo_init = _last_demo_init()

    class FalskCursor:
        def __init__(self) -> None:
            self._svar = [("alembic_version",), ("0008",), (False,)]

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, sql: str) -> None:
            pass

        def fetchone(self):
            return self._svar.pop(0)

    class FalskConn:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def cursor(self):
            return FalskCursor()

    monkeypatch.setattr(demo_init.psycopg, "connect", lambda *a, **kw: FalskConn())
    monkeypatch.setattr(demo_init, "_alembic_head", lambda: "0008")
    run_mock = MagicMock()
    monkeypatch.setattr(demo_init.subprocess, "run", run_mock)

    demo_init.init_metadata("postgresql://u:p@neon.example/metadata")
    run_mock.assert_not_called()
