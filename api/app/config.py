"""Oppsett fra miljøvariabler. Ingen hemmeligheter i koden; se `api/.env.example`."""

from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Innstillinger(BaseSettings):
    """Alle variabler har prefikset `DATASHEET_`, for eksempel `DATASHEET_METADATA_URL`."""

    model_config = SettingsConfigDict(env_prefix="DATASHEET_", extra="ignore")

    # SQLAlchemy-URL til metadatabasen, f.eks. postgresql+psycopg://bruker:passord@vert:5432/db
    metadata_url: str

    # Tokenkontroll (B3). Utsteder og publikum må stemme med tokenet.
    oidc_issuer: str
    oidc_audience: str = "datasheet-api"
    # Nøkkelsettet hentes fra URL og mellomlagres, eller leses fra fil når URL ikke kan nås.
    oidc_jwks_url: str | None = None
    oidc_jwks_fil: Path | None = None
    oidc_nokkel_levetid_s: int = 3600
    oidc_bruker_claim: str = "preferred_username"
    # Krav med stabil bruker-ID. Tomt: `oid` hvis tokenet har det (Entra), ellers `sub` (Keycloak).
    oidc_bruker_id_claim: str | None = None
    oidc_gruppe_claim: str = "groups"

    # Dataklasser kanalen er godkjent for (B12), kommaseparert. Tom: ingen kjøringer tillates.
    tillatte_dataklasser: str = ""
    # Grupper som får bruke styringsendepunktene (logg, verifisering), kommaseparert. Tom: ingen.
    styring_grupper: str = ""
    # Grenser for kjøringer. Grensen per time teller kjøringer som ble utført (ok, feil, tidsavbrudd).
    maks_kjoringer_per_time: int = 200
    # Avviste forsøk har en egen grense. Tom: 3 × maks_kjoringer_per_time.
    maks_avviste_per_time: int | None = None
    maks_nokler: int = 5000
    tidsavbrudd_s: float = 30.0

    @property
    def avviste_per_time(self) -> int:
        if self.maks_avviste_per_time is not None:
            return self.maks_avviste_per_time
        return 3 * self.maks_kjoringer_per_time

    @property
    def dataklasser(self) -> frozenset[str]:
        return _liste(self.tillatte_dataklasser)

    @property
    def styringsgrupper(self) -> frozenset[str]:
        return _liste(self.styring_grupper)


def _liste(verdi: str) -> frozenset[str]:
    return frozenset(v.strip() for v in verdi.split(",") if v.strip())
