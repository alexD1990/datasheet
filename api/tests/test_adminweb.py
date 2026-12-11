"""Admin-web under /admin/: filene, oppsettet og CSP-en (B5)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.adminweb import csp
from app.main import lag_app
from tests.conftest import lag_innstillinger


@pytest.fixture
def mappe(tmp_path: Path) -> Path:
    (tmp_path / "index.html").write_text("<!DOCTYPE html><title>Admin</title>")
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "a.js").write_text("console.log(1)")
    return tmp_path


def test_admin_serveres_med_oppsett_og_csp(api_db_url: str, jwks_fil: Path, mappe: Path) -> None:
    i = lag_innstillinger(api_db_url, jwks_fil).model_copy(
        update={"admin_mappe": mappe, "admin_oidc_utsteder": "http://localhost:8080/realms/datasheet"}
    )
    with TestClient(lag_app(i), base_url="http://localhost:8000") as k:
        r = k.get("/admin", follow_redirects=False)
        assert r.status_code == 308 and r.headers["location"] == "/admin/"
        r = k.get("/admin/")
        assert r.status_code == 200 and "<title>Admin</title>" in r.text
        policy = r.headers["content-security-policy"]
        assert "script-src 'self';" in policy
        assert "connect-src 'self' http://localhost:8080;" in policy
        assert "frame-ancestors 'none'" in policy
        assert r.headers["cache-control"] == "no-cache"
        assert r.headers["x-content-type-options"] == "nosniff"
        assert "cache-control" not in k.get("/admin/assets/a.js").headers
        o = k.get("/admin/oppsett.json").json()
        assert o == {
            "api": "http://localhost:8000",
            "palogging": "keycloak",
            "keycloak": {
                "utsteder": "http://localhost:8080/realms/datasheet",
                "klientId": "datasheet-admin",
                "scope": "openid",
            },
        }
        # API-et får ikke CSP-en for admin-web.
        assert "content-security-policy" not in k.get("/api/v1/helse").headers


def test_uten_mappe_finnes_ikke_admin(api_db_url: str, jwks_fil: Path) -> None:
    with TestClient(lag_app(lag_innstillinger(api_db_url, jwks_fil))) as k:
        assert k.get("/admin/").status_code == 404


def test_mappe_uten_index_stopper_oppstart(api_db_url: str, jwks_fil: Path, tmp_path: Path) -> None:
    i = lag_innstillinger(api_db_url, jwks_fil).model_copy(update={"admin_mappe": tmp_path})
    with pytest.raises(RuntimeError, match="ingen index.html"):
        lag_app(i)


def test_csp_for_entra(api_db_url: str, jwks_fil: Path) -> None:
    i = lag_innstillinger(api_db_url, jwks_fil).model_copy(
        update={"admin_palogging": "entra", "admin_entra_autoritet": "https://login.microsoftonline.com/abc"}
    )
    assert "connect-src 'self' https://login.microsoftonline.com;" in csp(i)
