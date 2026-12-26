"""Kontroll av påloggingstokens (B3).

API-et stoler bare på tokens som er signert med en nøkkel fra identitetsleverandørens nøkkelsett
(JWKS), har riktig utsteder og riktig publikum og ikke er utløpt. Gruppene leses fra tokenet;
tilgangsstyring på grupper kommer i fase 1.

Nøkkelsettet kan komme fra to steder:

- **URL** (`DATASHEET_OIDC_JWKS_URL`): hentes ved første behov og mellomlagres. Ukjent nøkkel-ID
  gir én ny henting (nøkkelrotasjon). Kan URL-en ikke nås, brukes forrige nøkkelsett videre.
  Bare én tråd henter om gangen, og låsen holdes ikke mens HTTP-kallet pågår: har vi et
  nøkkelsett fra før, bruker de andre forespørslene det i stedet for å vente.
- **Fil** (`DATASHEET_OIDC_JWKS_FIL`): for sikker sone uten tilgang til identitetsleverandøren.
  Driften legger nøkkelsettet inn manuelt; filen leses på nytt når den endres.

Er begge satt, brukes filen.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Any

import httpx
import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from .config import Innstillinger

log = logging.getLogger("datasheet.palogging")

TILLATTE_ALGORITMER = ["RS256"]
MIN_SEKUNDER_MELLOM_HENTINGER = 30
KLOKKESLINGRING_S = 30


class UgyldigToken(Exception):
    """Tokenet kan ikke godtas. Meldingen er ment for loggen, ikke for klienten."""


class ForMangeGrupper(UgyldigToken):
    """Entra har sendt en henvisning (`_claim_names`/`hasgroups`) i stedet for gruppelisten."""


class Bruker(BaseModel):
    # Stabil ID som aldri endres (Entra: `oid`, Keycloak: `sub`). Brukes i logg og tilgang.
    bruker_id: str
    # Visningsnavn/brukernavn (`preferred_username`). Kan endres, f.eks. ved navnebytte.
    bruker: str
    navn: str | None = None
    grupper: list[str]


class Nokkelsett:
    """Mellomlagret JWKS fra URL eller fil."""

    def __init__(
        self,
        jwks_url: str | None = None,
        jwks_fil: Path | None = None,
        levetid_s: int = 3600,
        klient: httpx.Client | None = None,
        klokke: Callable[[], float] = time.monotonic,
        statisk_jwks: dict[str, Any] | None = None,
    ) -> None:
        if not jwks_url and not jwks_fil and statisk_jwks is None:
            raise ValueError("Sett DATASHEET_OIDC_JWKS_URL eller DATASHEET_OIDC_JWKS_FIL")
        self._url = jwks_url
        self._fil = jwks_fil
        self._statisk = statisk_jwks is not None
        self._levetid_s = levetid_s
        self._klient = klient
        self._klokke = klokke
        self._las = threading.Lock()  # vokter feltene under; holdes aldri under HTTP-kall
        self._hent_las = threading.Lock()  # bare én henting om gangen
        self._nokler: dict[str, jwt.PyJWK] = _tolk_jwks(statisk_jwks) if statisk_jwks is not None else {}
        self._hentet: float | None = None
        self._fil_mtime: float | None = None

    def nokkel(self, kid: str) -> jwt.PyJWK:
        if self._statisk:
            return self._finn(kid)
        if self._fil:
            with self._las:
                self._les_fil_ved_endring()
                return self._finn(kid)

        with self._las:
            na = self._klokke()
            utlopt = self._hentet is None or na - self._hentet > self._levetid_s
            ukjent = kid not in self._nokler and na - (self._hentet or 0) > MIN_SEKUNDER_MELLOM_HENTINGER
            hentet_sist = self._hentet
        if utlopt or ukjent:
            self._oppdater(hentet_sist)
        with self._las:
            return self._finn(kid)

    def _finn(self, kid: str) -> jwt.PyJWK:
        try:
            return self._nokler[kid]
        except KeyError:
            raise UgyldigToken(f"ukjent nøkkel-ID {kid!r}") from None

    def _oppdater(self, hentet_sist: float | None) -> None:
        """Henter nøkkelsettet på nytt. Bare én tråd henter om gangen. Har vi nøkler fra før,
        venter ikke de andre trådene; de bruker det mellomlagrede nøkkelsettet."""
        if not self._hent_las.acquire(blocking=not self._nokler):
            return
        try:
            with self._las:
                if self._hentet != hentet_sist:
                    return  # en annen tråd hentet mens vi ventet
            try:
                nokler = self._hent_url()  # uten self._las
            except (httpx.HTTPError, ValueError, jwt.PyJWKError) as e:
                with self._las:
                    # Behold forrige nøkkelsett, og vent litt før neste forsøk.
                    self._hentet = self._klokke() if self._nokler else None
                    if self._nokler:
                        log.warning("Kunne ikke hente nøkkelsett (%s); bruker mellomlagret nøkkelsett", e)
                        return
                raise UgyldigToken(f"nøkkelsettet kan ikke hentes: {e}") from e
            with self._las:
                self._nokler = nokler
                self._hentet = self._klokke()
            log.info("Hentet %d nøkler fra %s", len(nokler), self._url)
        finally:
            self._hent_las.release()

    def _les_fil_ved_endring(self) -> None:
        assert self._fil is not None  # noqa: S101
        try:
            mtime = self._fil.stat().st_mtime
        except OSError as e:
            if self._nokler:
                log.warning("Kan ikke lese nøkkelfilen %s (%s); bruker forrige nøkkelsett", self._fil, e)
                return
            raise UgyldigToken(f"nøkkelfilen kan ikke leses: {e}") from e
        if mtime != self._fil_mtime:
            self._nokler = _tolk_jwks(json.loads(self._fil.read_text(encoding="utf-8")))
            self._fil_mtime = mtime
            log.info("Leste %d nøkler fra %s", len(self._nokler), self._fil)

    def _hent_url(self) -> dict[str, jwt.PyJWK]:
        assert self._url is not None  # noqa: S101
        klient = self._klient or httpx.Client(timeout=5)
        try:
            svar = klient.get(self._url)
            svar.raise_for_status()
            return _tolk_jwks(svar.json())
        finally:
            if self._klient is None:
                klient.close()


def _tolk_jwks(data: dict[str, Any]) -> dict[str, jwt.PyJWK]:
    nokler: dict[str, jwt.PyJWK] = {}
    for jwk in data.get("keys", []):
        if jwk.get("use", "sig") != "sig" or "kid" not in jwk:
            continue
        try:
            nokler[jwk["kid"]] = jwt.PyJWK(jwk)
        except jwt.PyJWKError:
            continue  # algoritmer vi ikke støtter, f.eks. krypteringsnøkler
    return nokler


class Tokenkontroll:
    def __init__(self, innstillinger: Innstillinger, nokkelsett: Nokkelsett) -> None:
        self._i = innstillinger
        self._nokkelsett = nokkelsett

    def kontroller(self, token: str) -> Bruker:
        try:
            hode = jwt.get_unverified_header(token)
        except jwt.PyJWTError as e:
            raise UgyldigToken(f"kan ikke lese tokenet: {e}") from e
        if hode.get("alg") not in TILLATTE_ALGORITMER:
            raise UgyldigToken(f"algoritmen {hode.get('alg')!r} er ikke tillatt")
        kid = hode.get("kid")
        if not kid:
            raise UgyldigToken("tokenet mangler nøkkel-ID")
        nokkel = self._nokkelsett.nokkel(kid)
        try:
            krav = jwt.decode(
                token,
                key=nokkel.key,
                algorithms=TILLATTE_ALGORITMER,
                audience=self._i.oidc_audience,
                issuer=self._i.oidc_issuer,
                leeway=KLOKKESLINGRING_S,
                options={"require": ["exp", "iat", "iss", "aud", "sub"]},
            )
        except jwt.PyJWTError as e:
            raise UgyldigToken(str(e)) from e

        bruker_id_krav = self._i.oidc_bruker_id_claim or ("oid" if "oid" in krav else "sub")
        bruker_id = krav.get(bruker_id_krav)
        if not isinstance(bruker_id, str) or not bruker_id:
            raise UgyldigToken(f"tokenet mangler stabil bruker-ID i {bruker_id_krav!r}")
        bruker = krav.get(self._i.oidc_bruker_claim) or bruker_id
        # Entra sender `_claim_names`/`hasgroups` i stedet for gruppene når brukeren har for mange.
        # Da vet vi ikke hvilke grupper brukeren har, og må avvise; en tom liste ville vært feil.
        henvisninger = krav.get("_claim_names")
        if krav.get("hasgroups") or (
            isinstance(henvisninger, dict) and self._i.oidc_gruppe_claim in henvisninger
        ):
            raise ForMangeGrupper(
                f"tokenet for {bruker_id} har for mange grupper og mangler gruppelisten; "
                "appregistreringen i Entra må bare sende grupper som er tildelt appen"
            )
        grupper = krav.get(self._i.oidc_gruppe_claim) or []
        if not isinstance(grupper, list) or not all(isinstance(g, str) for g in grupper):
            raise UgyldigToken("gruppene i tokenet har feil format")
        return Bruker(bruker_id=bruker_id, bruker=str(bruker), navn=krav.get("name"), grupper=sorted(grupper))


_bearer = HTTPBearer(auto_error=False)


def hent_bruker(
    request: Request,
    legitimasjon: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> Bruker:
    """FastAPI-avhengighet: gir innlogget bruker, eller svarer 401."""
    if legitimasjon is None or legitimasjon.scheme.lower() != "bearer":
        raise _ikke_innlogget("Mangler påloggingstoken")
    kontroll: Tokenkontroll = request.app.state.tokenkontroll
    try:
        return kontroll.kontroller(legitimasjon.credentials)
    except ForMangeGrupper as e:
        log.warning("Avviste token: %s", e)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Tokenet har for mange grupper til at tilgangen kan avgjøres. Kontakt IT.",
        ) from None
    except UgyldigToken as e:
        log.info("Avviste token: %s", e)
        raise _ikke_innlogget("Ugyldig påloggingstoken") from None


def _ikke_innlogget(melding: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=melding,
        headers={"WWW-Authenticate": "Bearer"},
    )
