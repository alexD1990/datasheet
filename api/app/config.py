"""Oppsett fra miljøvariabler. Ingen hemmeligheter i koden; se `api/.env.example`."""

from __future__ import annotations

import re
from pathlib import Path

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

MIN_NOKKELLENGDE = 32
_OPPHAV = re.compile(r"^https?://[a-z0-9]([a-z0-9.-]*[a-z0-9])?(:[0-9]{1,5})?$")


class Innstillinger(BaseSettings):
    """Alle variabler har prefikset `DATASHEET_`, for eksempel `DATASHEET_METADATA_URL`."""

    # hide_input_in_errors: en feil i oppsettet skal aldri skrive verdiene (passord i adresser,
    # nøkler) til loggen.
    model_config = SettingsConfigDict(env_prefix="DATASHEET_", extra="ignore", hide_input_in_errors=True)

    # SQLAlchemy-URL til metadatabasen, f.eks. postgresql+psycopg://bruker:passord@vert:5432/db
    metadata_url: str

    # Nøkkelen til HMAC i hash-kjeden (B15). Fra kundens hemmelighetslager, aldri fra metadatabasen.
    # Påkrevd: uten den starter ikke API-et.
    logg_hmac_nokkel: SecretStr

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
    # Opphav (scheme://vert[:port]) som får kalle API-et fra nettleseren (CORS), kommaseparert.
    # Typisk addin-web. Tom: ingen. Jokertegn og stier avvises.
    cors_opphav: str = ""
    # Grupper som får bruke styringsendepunktene (logg, verifisering), kommaseparert. Tom: ingen.
    styring_grupper: str = ""
    # Grenser for kjøringer. Grensen per time teller kjøringer som ble utført (ok, feil, tidsavbrudd).
    maks_kjoringer_per_time: int = 200
    # Avviste forsøk har en egen grense. Tom: 3 × maks_kjoringer_per_time.
    maks_avviste_per_time: int | None = None
    maks_nokler: int = 5000
    tidsavbrudd_s: float = 30.0

    @field_validator("logg_hmac_nokkel")
    @classmethod
    def _lang_nok(cls, v: SecretStr) -> SecretStr:
        if len(v.get_secret_value().strip()) < MIN_NOKKELLENGDE:
            raise ValueError(f"må ha minst {MIN_NOKKELLENGDE} tegn (for eksempel: openssl rand -hex 32)")
        return v

    @property
    def logg_nokkel(self) -> bytes:
        return self.logg_hmac_nokkel.get_secret_value().strip().encode("utf-8")

    @property
    def avviste_per_time(self) -> int:
        if self.maks_avviste_per_time is not None:
            return self.maks_avviste_per_time
        return 3 * self.maks_kjoringer_per_time

    @property
    def dataklasser(self) -> frozenset[str]:
        return _liste(self.tillatte_dataklasser)

    @field_validator("cors_opphav")
    @classmethod
    def _gyldige_opphav(cls, v: str) -> str:
        for opphav in _liste(v):
            if not _OPPHAV.match(opphav):
                raise ValueError(
                    f"{opphav!r} er ikke et gyldig opphav; skriv https://vert eller https://vert:port, "
                    "uten jokertegn, sti eller skråstrek til slutt"
                )
        return v

    @property
    def cors_opphav_liste(self) -> list[str]:
        return sorted(_liste(self.cors_opphav))

    @property
    def styringsgrupper(self) -> frozenset[str]:
        return _liste(self.styring_grupper)


def _liste(verdi: str) -> frozenset[str]:
    return frozenset(v.strip() for v in verdi.split(",") if v.strip())
