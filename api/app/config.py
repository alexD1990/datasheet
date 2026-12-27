"""Oppsett fra miljøvariabler. Ingen hemmeligheter i koden; se `api/.env.example`."""

from __future__ import annotations

import re
from datetime import time
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from .nokkelring import MIN_NOKKELLENGDE, Nokkelring, tolk_gamle_nokler, valider_nokkel_id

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
    # ID for den aktive nøkkelen (B27). Lagres på loggperioden, aldri selve nøkkelen.
    logg_nokkel_id: str = "default"
    # Tidligere nøkler for verifisering av eldre perioder (B27): JSON-objekt eller `id=nokkel,...`.
    logg_gamle_nokler: SecretStr = SecretStr("")
    # Lagringstid i hele kalendermåneder (B26). Tom = ingenting slettes.
    logg_lagringstid_maneder: int | None = None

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
    # Roller (fase 3): grupper fra tokenet, kommaseparert. Objekt-ID-er i Entra, navn i Keycloak.
    # Tom: ingen har rollen. Den som kaller et endepunkt, må ha rollen, ellers 403.
    # Analytikere lager utkast, testkjører og sender til godkjenning.
    analytiker_grupper: str = ""
    # Dataansvarlige godkjenner, avviser, trekker, styrer tilganger og behandler avvik.
    dataansvarlig_grupper: str = ""
    # Styring: søk, eksport og verifisering av revisjonsloggen, statistikk og avvik.
    styring_grupper: str = ""
    # Testkjøring av utkast: høyst så mange rader, alltid logget og merket som test.
    test_maks_rader: int = 20

    # Avviksregler (kjøres etter hver kjøring). Arbeidstid i kundens tidssone, f.eks. 07:00-17:00,
    # og arbeidsdager som ISO-ukedager (1 = mandag), f.eks. 1-5.
    avvik_mange_oppslag: int = 100
    avvik_mange_oppslag_minutter: int = 10
    # Samlet nøkkel-/radvolum per bruker i samme tidsvindu som `avvik_mange_oppslag`.
    avvik_mange_nokler: int = 5000
    avvik_mange_nokler_minutter: int | None = None
    avvik_mange_avviste: int = 10
    arbeidstid: str = "07:00-17:00"
    arbeidsdager: str = "1-5"
    tidssone: str = "Europe/Oslo"

    # Demo-modus (D3): stateløs 1-klikks rolleinnlogging uten Keycloak/Entra. Aldri i produksjon!
    demo_modus: bool = False
    # Ad-hoc SQL-test (`POST /admin/sql-test`) er av som standard. Den er alltid tilgjengelig i
    # demo-modus, og kan ellers bare slås på eksplisitt her. Alle kall logges i styringsloggen.
    sql_test_aktiv: bool = False
    # Mappe for demo-landingssiden (/demo/) og nettleser-regnearket (/demo/ark/). Kun aktiv i demo-modus.
    demo_mappe: Path | None = None

    # Admin-web (fase 3): de bygde filene og påloggingen i nettleseren. Mappen settes i API-bildet.
    admin_mappe: Path | None = None
    admin_palogging: str = "keycloak"
    # Utstederen slik nettleseren når den (kan være en annen adresse enn API-et bruker). Tom: oidc_issuer.
    admin_oidc_utsteder: str = ""
    admin_oidc_klient_id: str = "datasheet-admin"
    admin_oidc_scope: str = "openid"
    admin_entra_klient_id: str = ""
    admin_entra_autoritet: str = ""
    admin_entra_api_scope: str = ""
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

    @field_validator("logg_nokkel_id")
    @classmethod
    def _gyldig_nokkel_id(cls, v: str) -> str:
        return valider_nokkel_id(v)

    @field_validator("logg_gamle_nokler")
    @classmethod
    def _gyldige_gamle_nokler(cls, v: SecretStr) -> SecretStr:
        tolk_gamle_nokler(v.get_secret_value())
        return v

    @field_validator("logg_lagringstid_maneder")
    @classmethod
    def _positiv_lagringstid(cls, v: int | None) -> int | None:
        if v is not None and v < 1:
            raise ValueError("lagringstid må være minst 1 måned")
        return v

    @property
    def logg_nokkel(self) -> bytes:
        return self.logg_hmac_nokkel.get_secret_value().strip().encode("utf-8")

    @property
    def logg_nokkelring(self) -> Nokkelring:
        alle = tolk_gamle_nokler(self.logg_gamle_nokler.get_secret_value())
        aktiv = self.logg_nokkel
        alle[self.logg_nokkel_id] = aktiv
        return Nokkelring(aktiv_id=self.logg_nokkel_id, aktiv_nokkel=aktiv, alle=alle)

    @property
    def avviste_per_time(self) -> int:
        if self.maks_avviste_per_time is not None:
            return self.maks_avviste_per_time
        return 3 * self.maks_kjoringer_per_time

    @property
    def nokkelvolum_minutter(self) -> int:
        return self.avvik_mange_nokler_minutter or self.avvik_mange_oppslag_minutter

    @property
    def sql_test_tillatt(self) -> bool:
        return self.demo_modus or self.sql_test_aktiv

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

    @property
    def rollegrupper(self) -> dict[str, frozenset[str]]:
        return {
            "analytiker": _liste(self.analytiker_grupper),
            "dataansvarlig": _liste(self.dataansvarlig_grupper),
            "styring": _liste(self.styring_grupper),
        }

    @field_validator("arbeidstid")
    @classmethod
    def _gyldig_arbeidstid(cls, v: str) -> str:
        _tolk_arbeidstid(v)
        return v

    @field_validator("arbeidsdager")
    @classmethod
    def _gyldige_dager(cls, v: str) -> str:
        _tolk_dager(v)
        return v

    @field_validator("tidssone")
    @classmethod
    def _gyldig_tidssone(cls, v: str) -> str:
        try:
            ZoneInfo(v)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError(f"ukjent tidssone {v!r}; bruk f.eks. Europe/Oslo") from None
        return v

    @field_validator("admin_palogging")
    @classmethod
    def _gyldig_palogging(cls, v: str) -> str:
        if v not in ("keycloak", "entra", "demo"):
            raise ValueError("må være keycloak, entra eller demo")
        return v

    @model_validator(mode="after")
    def _demo_aldri_med_entra(self) -> Innstillinger:
        if self.demo_modus:
            if self.admin_palogging == "entra" or "login.microsoftonline.com" in self.oidc_issuer.lower():
                raise ValueError("DATASHEET_DEMO_MODUS kan aldri brukes sammen med Entra ID")
        elif self.admin_palogging == "demo":
            raise ValueError("DATASHEET_ADMIN_PALOGGING=demo krever DATASHEET_DEMO_MODUS=1")
        return self

    @property
    def arbeidstid_fra_til(self) -> tuple[time, time]:
        return _tolk_arbeidstid(self.arbeidstid)

    @property
    def arbeidsdager_sett(self) -> frozenset[int]:
        return _tolk_dager(self.arbeidsdager)

    @property
    def sone(self) -> ZoneInfo:
        return ZoneInfo(self.tidssone)


def _tolk_arbeidstid(v: str) -> tuple[time, time]:
    m = re.fullmatch(r"\s*(\d{1,2}):(\d{2})\s*-\s*(\d{1,2}):(\d{2})\s*", v)
    if not m:
        raise ValueError("skriv arbeidstiden som TT:MM-TT:MM, f.eks. 07:00-17:00")
    try:
        fra, til = time(int(m[1]), int(m[2])), time(int(m[3]), int(m[4]))
    except ValueError:
        raise ValueError("ugyldig klokkeslett i arbeidstiden") from None
    if fra >= til:
        raise ValueError("arbeidstiden må slutte etter at den begynner")
    return fra, til


def _tolk_dager(v: str) -> frozenset[int]:
    dager: set[int] = set()
    for del_ in (d.strip() for d in v.split(",") if d.strip()):
        m = re.fullmatch(r"([1-7])(?:-([1-7]))?", del_)
        if not m:
            raise ValueError("skriv arbeidsdagene som ukedager 1-7 (1 = mandag), f.eks. 1-5")
        fra, til = int(m[1]), int(m[2] or m[1])
        if fra > til:
            raise ValueError("ugyldig intervall i arbeidsdagene")
        dager.update(range(fra, til + 1))
    if not dager:
        raise ValueError("minst én arbeidsdag")
    return frozenset(dager)


def _liste(verdi: str) -> frozenset[str]:
    return frozenset(v.strip() for v in verdi.split(",") if v.strip())
