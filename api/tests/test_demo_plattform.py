"""Tester for demo-plattformen (D1–D6): nye nøkkeltyper, stateløs demo-auth, skjema-utforsker og SQL-test."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError
from sqlalchemy import create_engine

from app.config import Innstillinger
from app.koblinger.postgres import PostgresKobling
from app.main import lag_app
from app.nokkeltyper import UgyldigNokkel, normaliser
from app.skjema_utforsker import UgyldigSql, hent_skjemaer, kjor_sql_test, syntetisk_forhandsvisning

from .conftest import DOD_DATABASE, LOGG_NOKKEL


def test_nye_nokkeltyper_regnr_kundenr_varenr() -> None:
    assert normaliser("regnr", "el 90123") == "EL90123"
    assert normaliser("regnr", "AB-12345") == "AB12345"
    assert normaliser("kundenr", "k100001") == "K-100001"
    assert normaliser("kundenr", "K-100002") == "K-100002"
    assert normaliser("varenr", "sku1001") == "SKU-1001"
    assert normaliser("varenr", "SKU-1004") == "SKU-1004"

    with pytest.raises(UgyldigNokkel):
        normaliser("regnr", "12345")
    with pytest.raises(UgyldigNokkel):
        normaliser("kundenr", "999")
    with pytest.raises(UgyldigNokkel):
        normaliser("varenr", "ABC")


def test_demo_modus_kan_aldri_brukes_med_entra() -> None:
    with pytest.raises(ValidationError, match="Entra"):
        Innstillinger(
            metadata_url=DOD_DATABASE,
            logg_hmac_nokkel=SecretStr(LOGG_NOKKEL),
            oidc_issuer="https://login.microsoftonline.com/tenant/v2.0",
            demo_modus=True,
            admin_palogging="demo",
        )


def test_demo_token_rute_finnes_kun_i_demo_modus() -> None:
    prod_app = lag_app(
        Innstillinger(
            metadata_url=DOD_DATABASE,
            logg_hmac_nokkel=SecretStr(LOGG_NOKKEL),
            oidc_issuer="http://localhost:8080/realms/datasheet",
            oidc_jwks_url="http://localhost:8080/jwks",
            demo_modus=False,
        )
    )
    with TestClient(prod_app) as c:
        assert c.post("/api/v1/demo/token", json={"rolle": "admin"}).status_code == 404

    demo_app = lag_app(
        Innstillinger(
            metadata_url=DOD_DATABASE,
            logg_hmac_nokkel=SecretStr(LOGG_NOKKEL),
            oidc_issuer="https://demo.datasheet.local",
            demo_modus=True,
            admin_palogging="demo",
            analytiker_grupper="analytikere",
            dataansvarlig_grupper="dataansvarlige",
            styring_grupper="dataansvarlige",
        )
    )
    with TestClient(demo_app) as c:
        for rolle, forventede_roller in (
            ("saksbehandler", []),
            ("analytiker", ["analytiker"]),
            ("admin", ["analytiker", "dataansvarlig", "styring"]),
        ):
            r = c.post("/api/v1/demo/token", json={"rolle": rolle})
            assert r.status_code == 200
            token = r.json()["access_token"]
            meg = c.get("/api/v1/meg", headers={"Authorization": f"Bearer {token}"})
            assert meg.status_code == 200
            assert sorted(meg.json()["roller"]) == forventede_roller


def test_skjema_utforsker_syntetisk_preview_og_sql_test(varehus_url: str) -> None:
    engine = create_engine(varehus_url)
    try:
        skjemaer = hent_skjemaer(engine)
        navn = {s.skjema for s in skjemaer}
        assert "datasheet" in navn

        preview = syntetisk_forhandsvisning(engine, "datasheet", "person")
        assert preview is not None
        assert preview["syntetisk"] is True
        assert len(preview["rader"]) == 5
        assert "fnr" in preview["kolonner"]
        # Systemskjemaer er aldri tillatt.
        assert syntetisk_forhandsvisning(engine, "pg_catalog", "pg_tables") is None
    finally:
        engine.dispose()

    kob = PostgresKobling(varehus_url)
    try:
        svar = kjor_sql_test(kob, "postgres", "SELECT fnr, poststed FROM datasheet.person LIMIT 3", {})
        assert svar["antall_rader"] == 3
        assert svar["kolonner"] == ["fnr", "poststed"]

        with pytest.raises(UgyldigSql):
            kjor_sql_test(kob, "postgres", "DELETE FROM datasheet.person", {})
    finally:
        kob.lukk()
