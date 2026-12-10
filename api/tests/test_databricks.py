"""Tester mot Azure Databricks (B4).

Kjører bare når `DATABRICKS_SERVER_HOSTNAME`, `DATABRICKS_HTTP_PATH` og `DATABRICKS_TOKEN` er satt,
og alltid mot et eget test-arbeidsområde, aldri arbeidsgiverens miljø. Koblingen kommer i fase 1;
til da sjekker testen bare at SQL warehouse svarer.
"""

from __future__ import annotations

import os

import pytest

from tests.conftest import DATABRICKS_VARIABLER

pytestmark = pytest.mark.databricks


def test_sql_warehouse_svarer() -> None:
    sql = pytest.importorskip(
        "databricks.sql", reason="databricks-sql-connector kommer med koblingen i fase 1"
    )
    with (
        sql.connect(
            server_hostname=os.environ["DATABRICKS_SERVER_HOSTNAME"],
            http_path=os.environ["DATABRICKS_HTTP_PATH"],
            access_token=os.environ["DATABRICKS_TOKEN"],
        ) as conn,
        conn.cursor() as cur,
    ):
        cur.execute("SELECT 1")
        assert cur.fetchone()[0] == 1


def test_hoppes_over_uten_miljovariabler(pytestconfig: pytest.Config) -> None:
    """Når denne testen kjører, er alle variablene satt; ellers er den hoppet over som resten."""
    assert all(os.environ.get(v) for v in DATABRICKS_VARIABLER)
