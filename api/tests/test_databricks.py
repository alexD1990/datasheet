"""Integrasjonstester mot Azure Databricks (B4).

Kjører bare når `DATABRICKS_SERVER_HOSTNAME`, `DATABRICKS_HTTP_PATH` og `DATABRICKS_TOKEN` er satt,
og alltid mot et eget test-arbeidsområde, aldri arbeidsgiverens miljø. Enhetstestene for koblingen
ligger i `test_koblinger.py` og kjører alltid.
"""

from __future__ import annotations

import os
import uuid

import pytest

from app.koblinger import lag_kobling
from tests.conftest import DATABRICKS_VARIABLER

pytestmark = pytest.mark.databricks


@pytest.fixture
def url() -> str:
    pytest.importorskip(
        "databricks.sqlalchemy", reason="installer den valgfrie pakken: uv sync --extra databricks"
    )
    return (
        f"databricks://token:{os.environ['DATABRICKS_TOKEN']}@{os.environ['DATABRICKS_SERVER_HOSTNAME']}"
        f"?http_path={os.environ['DATABRICKS_HTTP_PATH']}"
    )


def test_variablene_er_satt() -> None:
    """Når denne testen kjører, er alle variablene satt; ellers er den hoppet over som resten."""
    assert all(os.environ.get(v) for v in DATABRICKS_VARIABLER)


def test_kjorer_med_bundne_parametere_og_merke(url: str) -> None:
    k = lag_kobling("databricks", "DATASHEET_KOBLING_DATABRICKS", {"DATASHEET_KOBLING_DATABRICKS": url})
    try:
        r = k.kjor(
            "SELECT :a AS a, 2 AS b", {"a": 1}, maks_rader=10, tidsavbrudd_s=30, kjoring_id=uuid.uuid4()
        )
        assert r.kolonner == ["a", "b"]
        assert [tuple(map(int, x)) for x in r.rader] == [(1, 2)]
    finally:
        k.lukk()


def test_berikelse_med_bolker(url: str) -> None:
    k = lag_kobling("databricks", "DATASHEET_KOBLING_DATABRICKS", {"DATASHEET_KOBLING_DATABRICKS": url})
    try:
        nokler = [str(i) for i in range(1500)]
        r = k.kjor(
            "SELECT id AS nokkel FROM (SELECT explode(sequence(0, 2000)) AS id_tall) "
            "LATERAL VIEW OUTER explode(array(cast(id_tall AS string))) t AS id WHERE id IN (:nokler)",
            {"nokler": nokler},
            maks_rader=5000,
            tidsavbrudd_s=60,
            kjoring_id=uuid.uuid4(),
        )
        assert len(r.rader) == 1500
        assert len(r.sql_tekster) == 2
    finally:
        k.lukk()
