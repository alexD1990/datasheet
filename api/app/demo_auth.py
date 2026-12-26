"""Stateløs 1-klikks demo-pålogging (D3).

Kun aktiv når `DATASHEET_DEMO_MODUS=1`. Genererer et kortvarig RSA-nøkkelpar i minnet ved oppstart
og utsteder RS256-tokens for tre faste demobrukere (`saksbehandler`, `analytiker`, `admin`) uten
noen ekstern innloggingsdatabase eller Keycloak.

Sikkerhet:
- Ruten `POST /api/v1/demo/token` monteres IKKE når `demo_modus` er False (gir 404).
- API-et nekter å starte dersom `demo_modus=True` kombineres med Entra ID eller produksjons-OIDC.
"""

from __future__ import annotations

import json
import time
import uuid
from typing import Any, Literal

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import APIRouter, Request
from pydantic import BaseModel

DemoRolle = Literal["saksbehandler", "analytiker", "admin"]

DEMO_UTSTEDER = "https://demo.datasheet.local"
DEMO_PUBLIKUM = "datasheet-api"

DEMO_BRUKERE: dict[DemoRolle, dict[str, Any]] = {
    "saksbehandler": {
        "oid": "00000000-0000-4000-8000-000000000001",
        "preferred_username": "sara.demo",
        "name": "Sara Saksbehandler (Demo)",
        "groups": ["saksbehandlere"],
    },
    "analytiker": {
        "oid": "00000000-0000-4000-8000-000000000002",
        "preferred_username": "anders.demo",
        "name": "Anders Analytiker (Demo)",
        "groups": ["analytikere"],
    },
    "admin": {
        "oid": "00000000-0000-4000-8000-000000000003",
        "preferred_username": "dina.demo",
        "name": "Dina Admin (Demo)",
        "groups": ["saksbehandlere", "analytikere", "dataansvarlige"],
    },
}


class DemoUtsteder:
    """Lokal RSA-utsteder i minnet for demo-modus."""

    def __init__(self, utsteder: str = DEMO_UTSTEDER, publikum: str = DEMO_PUBLIKUM) -> None:
        self.utsteder = utsteder
        self.publikum = publikum
        self.kid = f"demo-{uuid.uuid4().hex[:8]}"
        self._privat = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    def jwks(self) -> dict[str, Any]:
        offentlig = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(self._privat.public_key()))
        offentlig.update(kid=self.kid, use="sig", alg="RS256")
        return {"keys": [offentlig]}

    def utsted(self, rolle: DemoRolle, levetid_s: int = 3600) -> str:
        na = int(time.time())
        profil = DEMO_BRUKERE[rolle]
        krav = {
            "iss": self.utsteder,
            "aud": self.publikum,
            "sub": profil["oid"],
            "oid": profil["oid"],
            "preferred_username": profil["preferred_username"],
            "name": profil["name"],
            "groups": list(profil["groups"]),
            "iat": na,
            "exp": na + levetid_s,
        }
        return jwt.encode(krav, self._privat, algorithm="RS256", headers={"kid": self.kid})


class DemoTokenInn(BaseModel):
    rolle: DemoRolle


class DemoTokenUt(BaseModel):
    access_token: str
    rolle: DemoRolle
    bruker: str
    navn: str


demo_ruter = APIRouter(prefix="/api/v1/demo", tags=["demo"])


@demo_ruter.post("/token")
def hent_demo_token(request: Request, inn: DemoTokenInn) -> DemoTokenUt:
    """Utsteder et kortlevd demo-token for valgt rolle (kun tilgjengelig i demo-modus)."""
    utsteder: DemoUtsteder = request.app.state.demo_utsteder
    profil = DEMO_BRUKERE[inn.rolle]
    return DemoTokenUt(
        access_token=utsteder.utsted(inn.rolle),
        rolle=inn.rolle,
        bruker=profil["preferred_username"],
        navn=profil["name"],
    )
