"""Felles testoppsett.

Tester som trenger databaser, leser adressene fra miljøet og hoppes over når de mangler:

- `DATASHEET_TEST_METADATA_URL`: en tom Postgres-database testene kan migrere opp og ned.
- `DATASHEET_TEST_VAREHUS_URL`: demo-varehuset, logget inn som lesebrukeren.

Tester merket `databricks` hoppes over når `DATABRICKS_*`-variablene mangler.
"""

from __future__ import annotations

import json
import os
import time
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from app.config import Innstillinger
from app.main import lag_app

UTSTEDER = "http://localhost:8080/realms/datasheet"
PUBLIKUM = "datasheet-api"
# En adresse som aldri svarer, for tester som ikke trenger metadatabasen.
DOD_DATABASE = "postgresql+psycopg://ingen:ingen@127.0.0.1:1/ingen"

DATABRICKS_VARIABLER = ("DATABRICKS_SERVER_HOSTNAME", "DATABRICKS_HTTP_PATH", "DATABRICKS_TOKEN")


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    mangler = [v for v in DATABRICKS_VARIABLER if not os.environ.get(v)]
    if not mangler:
        return
    hopp = pytest.mark.skip(reason=f"mangler {', '.join(mangler)}")
    for item in items:
        if "databricks" in item.keywords:
            item.add_marker(hopp)


class Utsteder:
    """En falsk identitetsleverandør: lager nøkkelpar og signerer tokens."""

    def __init__(self) -> None:
        self.kid = f"test-{uuid.uuid4().hex[:8]}"
        self.privat = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    def jwks(self) -> dict[str, Any]:
        offentlig = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(self.privat.public_key()))
        offentlig.update(kid=self.kid, use="sig", alg="RS256")
        return {"keys": [offentlig]}

    def token(self, **overstyr: Any) -> str:
        na = int(time.time())
        krav: dict[str, Any] = {
            "iss": UTSTEDER,
            "aud": PUBLIKUM,
            "sub": "1b2c3d4e",
            "iat": na,
            "exp": na + 300,
            "preferred_username": "saksbehandler",
            "name": "Sara Saksbehandler",
            "groups": ["saksbehandlere"],
        }
        krav.update(overstyr)
        krav = {k: v for k, v in krav.items() if v is not None}
        return jwt.encode(krav, self.privat, algorithm="RS256", headers={"kid": self.kid})


@pytest.fixture(scope="session")
def utsteder() -> Utsteder:
    return Utsteder()


@pytest.fixture
def jwks_fil(tmp_path: Path, utsteder: Utsteder) -> Path:
    fil = tmp_path / "jwks.json"
    fil.write_text(json.dumps(utsteder.jwks()), encoding="utf-8")
    return fil


def lag_innstillinger(metadata_url: str, jwks_fil: Path) -> Innstillinger:
    return Innstillinger(
        metadata_url=metadata_url,
        oidc_issuer=UTSTEDER,
        oidc_audience=PUBLIKUM,
        oidc_jwks_fil=jwks_fil,
    )


@pytest.fixture
def klient(jwks_fil: Path) -> Iterator[TestClient]:
    with TestClient(lag_app(lag_innstillinger(DOD_DATABASE, jwks_fil))) as k:
        yield k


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


@pytest.fixture(scope="session")
def metadata_url() -> str:
    url = os.environ.get("DATASHEET_TEST_METADATA_URL")
    if not url:
        pytest.skip("mangler DATASHEET_TEST_METADATA_URL")
    _sorg_for_database(url)
    return url


@pytest.fixture(scope="session")
def varehus_url() -> str:
    url = os.environ.get("DATASHEET_TEST_VAREHUS_URL")
    if not url:
        pytest.skip("mangler DATASHEET_TEST_VAREHUS_URL")
    return url
