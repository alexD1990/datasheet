"""Kjøring av en publisert spørring: tilgang, validering, binding, grenser, utføring og logg.

Flyten (se `docs/arkitektur.md`):

1. Hent den publiserte versjonen. Finnes den ikke, svar 404 (ingenting å logge mot).
2. Grensen for avviste forsøk per time. Når den nås, logges ett avvist forsøk med grunnen; forsøk
   etter det avvises med 429 uten loggrad til timen er omme, så ingen kan fylle loggen.
3. Tilgang: minst én gruppe har tilgang, dataklassen er godkjent (B12), brukeren er under grensen
   for kjøringer per time (ok, feil og tidsavbrudd), og formål er fylt ut når tilgangen krever det.
4. Parametere valideres mot de erklærte; nøkler normaliseres, ugyldige sendes aldri til databasen.
5. SQL-en kontrolleres på nytt i koblingens dialekt.
6. Koblingen kjører SQL-en med bundne parametere, tidsavbrudd og radgrense.
7. Kjøringen logges i hash-kjeden **før** svaret gis. Avviste forsøk logges med status `avvist` og
   grunnen.

Resultatdata lagres aldri. `parametre` i loggen har de normaliserte verdiene, også nøklene (B14).
"""

from __future__ import annotations

import logging
import re
import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import Engine

from . import logg
from .config import Innstillinger
from .katalog import KatalogFeil, ParameterDef, Versjon, hent_publisert, hent_versjon
from .koblinger import Kobling, KoblingsFeil, Tidsavbrudd, lag_kobling
from .nokkeltyper import NOKKELTYPER, UgyldigNokkel, UgyldigVerdi, normaliser, normaliser_liste
from .palogging import Bruker
from .sqlkontroll import RESERVERTE_PARAMETERE, UlovligSql, kontroller
from .tilgang import Tilgang, effektiv_tilgang, tell_kjoringer

log = logging.getLogger("datasheet.kjoring")

MAKS_TEKSTLENGDE = 1000
MAKS_FORMAALLENGDE = 500
_KONTROLLTEGN = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


class Avvist(Exception):  # noqa: N818
    """Kjøringen ble ikke gjort. `melding` er på norsk og går til brukeren."""

    def __init__(self, status_kode: int, melding: str, kjoring_id: uuid.UUID | None = None) -> None:
        super().__init__(melding)
        self.status_kode = status_kode
        self.melding = melding
        self.kjoring_id = kjoring_id


class UgyldigParameter(ValueError):
    pass


def kolonnetyper(kolonner: list[str], rader: list[tuple[Any, ...]] | list[list[Any]]) -> list[str]:
    """Typen til hver kolonne, utledet av verdiene (første verdi som ikke er tom), ikke av plattformen,
    så den er lik på alle koblinger: `tekst`, `tall`, `dato`, `tidspunkt` eller `boolsk`. En kolonne
    uten verdier er `tekst`. Klienter bruker typen til å velge format (f.eks. ekte datoer i Excel)."""
    typer: list[str] = []
    for k in range(len(kolonner)):
        typen = "tekst"
        for rad in rader:
            v = rad[k]
            if v is None:
                continue
            if isinstance(v, bool):
                typen = "boolsk"
            elif isinstance(v, datetime):
                typen = "tidspunkt"
            elif isinstance(v, date):
                typen = "dato"
            elif isinstance(v, int | float | Decimal):
                typen = "tall"
            break
        typer.append(typen)
    return typer


@dataclass
class Svar:
    kjoring_id: uuid.UUID
    kolonner: list[str]
    rader: list[list[Any]]
    avkortet: bool
    antall_rader: int
    ugyldige_nokler: list[UgyldigVerdi] | None = field(default=None)
    kolonnetyper: list[str] = field(default_factory=list)


class Koblingslager:
    """Én kobling (og tilkoblingspool) per dialekt og hemmelighet, laget ved første bruk."""

    def __init__(self) -> None:
        self._koblinger: dict[tuple[str, str], Kobling] = {}
        self._las = threading.Lock()

    def hent_fra_ref(self, dialekt: str, hemmelighet_ref: str) -> Kobling:
        nokkel = (dialekt, hemmelighet_ref)
        with self._las:
            if nokkel not in self._koblinger:
                self._koblinger[nokkel] = lag_kobling(*nokkel)
            return self._koblinger[nokkel]

    def hent(self, versjon: Versjon) -> Kobling:
        return self.hent_fra_ref(versjon.dialekt, versjon.hemmelighet_ref)

    def lukk(self) -> None:
        with self._las:
            for k in self._koblinger.values():
                k.lukk()
            self._koblinger.clear()


# --- parametere ---


def _konverter(type_: str, verdi: Any) -> Any:
    if type_ == "tekst":
        if not isinstance(verdi, str):
            raise UgyldigParameter("må være tekst")
        if len(verdi) > MAKS_TEKSTLENGDE:
            raise UgyldigParameter(f"er lengre enn {MAKS_TEKSTLENGDE} tegn")
        if _KONTROLLTEGN.search(verdi):
            raise UgyldigParameter("inneholder kontrolltegn")
        return verdi
    if type_ == "tall":
        if isinstance(verdi, bool) or not isinstance(verdi, int | float | str):
            raise UgyldigParameter("må være et tall")
        if isinstance(verdi, int):
            return verdi
        try:
            tall = Decimal(verdi.strip().replace(",", ".") if isinstance(verdi, str) else repr(verdi))
        except InvalidOperation:
            raise UgyldigParameter("må være et tall") from None
        if not tall.is_finite():
            raise UgyldigParameter("må være et tall")
        return int(tall) if tall == tall.to_integral_value() else tall
    if type_ == "dato":
        if isinstance(verdi, str):
            for fmt in ("%Y-%m-%d", "%d.%m.%Y"):
                try:
                    return datetime.strptime(verdi.strip(), fmt).date()  # noqa: DTZ007
                except ValueError:
                    pass
        raise UgyldigParameter("må være en dato (ÅÅÅÅ-MM-DD eller DD.MM.ÅÅÅÅ)")
    if type_ in NOKKELTYPER:
        try:
            return normaliser(type_, verdi)
        except UgyldigNokkel as e:
            raise UgyldigParameter(f"er ikke et gyldig {type_}: {e}") from None
    raise UgyldigParameter(f"har ukjent type {type_}")


def bind_parametre(
    defs: tuple[ParameterDef, ...], verdier: dict[str, Any], maks_liste: int
) -> dict[str, Any]:
    """Validerer og konverterer parameterne fra klienten mot de erklærte."""
    if reserverte := set(verdier) & RESERVERTE_PARAMETERE:
        raise UgyldigParameter(f"{', '.join(sorted(reserverte))} kan ikke settes av klienten")
    kjente = {d.navn for d in defs}
    if ukjente := set(verdier) - kjente:
        raise UgyldigParameter(f"ukjente parametere: {', '.join(sorted(ukjente))}")
    bundet: dict[str, Any] = {}
    for d in defs:
        verdi = verdier.get(d.navn)
        if verdi is None or verdi == "" or verdi == []:
            if d.pakrevd:
                raise UgyldigParameter(f"{d.navn} må fylles ut")
            bundet[d.navn] = None
            continue
        try:
            if d.er_liste:
                if not isinstance(verdi, list):
                    raise UgyldigParameter("må være en liste")
                if len(verdi) > maks_liste:
                    raise UgyldigParameter(f"har flere enn {maks_liste} verdier")
                bundet[d.navn] = [_konverter(d.type, v) for v in verdi]
            else:
                if isinstance(verdi, list | dict):
                    raise UgyldigParameter("må være én verdi")
                bundet[d.navn] = _konverter(d.type, verdi)
        except UgyldigParameter as e:
            raise UgyldigParameter(f"{d.navn} {e}") from None
    return bundet


def _trygg_loggverdi(verdi: Any, maks_liste: int) -> Any:
    """Gjør en verdi fra klienten trygg å logge ved avvisning: kjente typer, kort tekst, korte lister."""
    if isinstance(verdi, list):
        return [_trygg_loggverdi(v, maks_liste) for v in verdi[:maks_liste]]
    try:
        verdi = logg.til_loggverdi(verdi)
    except TypeError:
        verdi = str(verdi)
    return verdi[:MAKS_TEKSTLENGDE] if isinstance(verdi, str) else verdi


# --- motoren ---


def _na() -> datetime:
    return datetime.now(UTC)


class Kjoremotor:
    def __init__(
        self,
        innstillinger: Innstillinger,
        metadata: Engine,
        koblinger: Koblingslager,
        klokke: Callable[[], datetime] = _na,
    ) -> None:
        self._i = innstillinger
        self._metadata = metadata
        self._koblinger = koblinger
        # Tiden grensene per time regnes fra. Kan byttes i tester.
        self.klokke = klokke
        # Kalles med kjoring_id etter at en vanlig kjøring er logget (avviksreglene, se avvik.py).
        self.etter_kjoring: Callable[[uuid.UUID], None] | None = None

    def kjor(
        self,
        bruker: Bruker,
        sporring_id: int,
        *,
        parametre: dict[str, Any],
        formaal: str | None,
        nokler: list[Any] | None = None,
    ) -> Svar:
        with self._metadata.connect() as conn:
            versjon = hent_publisert(conn, sporring_id)
            if versjon is None:
                raise Avvist(404, "Fant ingen publisert spørring med denne ID-en")
            tilgang = effektiv_tilgang(conn, sporring_id, bruker.grupper)
        svar = self._utfor(
            bruker, versjon, parametre=parametre, formaal=formaal, nokler=nokler, tilgang=tilgang
        )
        return svar

    def testkjor(
        self,
        bruker: Bruker,
        versjon_id: int,
        *,
        parametre: dict[str, Any],
        formaal: str | None,
        nokler: list[Any] | None = None,
    ) -> Svar:
        """Testkjøring av et utkast (eller en versjon til godkjenning) fra admin-web: samme kontroller
        som en vanlig kjøring, men uten tilgangstabellen, med radgrensen `test_maks_rader` og merket
        som test i loggen. Rollen (analytiker eller dataansvarlig) sjekkes av ruten."""
        with self._metadata.connect() as conn:
            try:
                versjon = hent_versjon(conn, versjon_id)
            except KatalogFeil:
                raise Avvist(404, "Fant ingen versjon med denne ID-en") from None
        if versjon.status == "trukket":
            raise Avvist(400, "Versjonen er trukket og kan ikke testkjøres")
        return self._utfor(
            bruker,
            versjon,
            parametre=parametre,
            formaal=(formaal or "").strip() or "Testkjøring i admin-web",
            nokler=nokler,
            tilgang=Tilgang(krever_formaal=False, maks_rader=self._i.test_maks_rader),
            test=True,
        )

    def _utfor(
        self,
        bruker: Bruker,
        versjon: Versjon,
        *,
        parametre: dict[str, Any],
        formaal: str | None,
        nokler: list[Any] | None,
        tilgang: Tilgang | None,
        test: bool = False,
    ) -> Svar:
        kjoring_id = uuid.uuid4()
        berikelse = nokler is not None
        formaal = (formaal or "").strip() or None
        with self._metadata.connect() as conn:
            telling = tell_kjoringer(conn, bruker.bruker_id, self.klokke() - timedelta(hours=1))

        # Alltid hashen av versjonens SQL, uansett status, så den kan slås opp mot versjonen.
        sql_hash = logg.sha256(versjon.sql)

        # Det som logges hvis forsøket avvises: forespørselen slik den kom, gjort trygg for loggen.
        m = self._i.maks_nokler
        raa: dict[str, Any] = {k[:100]: _trygg_loggverdi(v, m) for k, v in list(parametre.items())[:50]}
        if berikelse:
            raa["nokler"] = _trygg_loggverdi(nokler or [], m)

        def logg_rad(
            parametre: dict[str, Any],
            antall: int | None,
            ms: int | None,
            status: str,
            grunn: str | None = None,
        ) -> None:
            self._logg(
                kjoring_id,
                bruker,
                versjon,
                parametre,
                formaal,
                antall,
                ms,
                status,
                sql_hash,
                grunn=grunn,
                test=test,
            )

        def avvis(status_kode: int, melding: str) -> Avvist:
            logg_rad(raa, None, None, "avvist", grunn=melding)
            log.info("Kjøring %s avvist (%s): %s", kjoring_id, status_kode, melding)
            self._etter(kjoring_id, test)
            return Avvist(status_kode, melding, kjoring_id)

        maks_avviste = self._i.avviste_per_time
        if telling.avviste >= maks_avviste:
            melding = (
                f"Du har nådd grensen på {maks_avviste} avviste forsøk i timen. Vent litt og prøv igjen."
            )
            if telling.avviste == maks_avviste:
                # Det første forsøket over grensen logges, med grunnen. Resten logges ikke.
                raise avvis(429, melding)
            log.warning(
                "Forsøk fra %s avvist uten loggrad: grensen for avviste forsøk er nådd", bruker.bruker_id
            )
            raise Avvist(429, melding)
        if tilgang is None:
            raise avvis(403, "Du har ikke tilgang til denne spørringen")
        if versjon.dataklasse not in self._i.dataklasser:
            raise avvis(403, f"Dataklassen «{versjon.dataklasse}» er ikke godkjent for denne kanalen")
        if telling.utforte >= self._i.maks_kjoringer_per_time:
            raise avvis(429, f"Du har nådd grensen på {self._i.maks_kjoringer_per_time} kjøringer i timen")
        if berikelse != (versjon.inn_nokkeltype is not None):
            raise avvis(
                400,
                "Spørringen er en berikelse; bruk /berik"
                if not berikelse
                else "Spørringen er ikke en berikelse; bruk /kjor",
            )
        if tilgang.krever_formaal and not formaal:
            raise avvis(400, "Formål eller saksnummer må fylles ut")
        if formaal and (len(formaal) > MAKS_FORMAALLENGDE or _KONTROLLTEGN.search(formaal)):
            raise avvis(400, f"Formålet kan ha høyst {MAKS_FORMAALLENGDE} tegn og ingen kontrolltegn")

        try:
            bundet = bind_parametre(versjon.parametere, parametre, self._i.maks_nokler)
        except UgyldigParameter as e:
            raise avvis(400, f"Ugyldig parameter: {e}") from None

        ugyldige: list[UgyldigVerdi] | None = None
        if berikelse:
            assert nokler is not None and versjon.inn_nokkeltype is not None  # noqa: S101
            if len(nokler) > self._i.maks_nokler:
                raise avvis(400, f"Høyst {self._i.maks_nokler} nøkler per kall")
            gyldige, ugyldige = normaliser_liste(versjon.inn_nokkeltype, nokler)
            bundet["nokler"] = gyldige

        try:
            kontrollert = kontroller(
                versjon.sql, versjon.dialekt, (p.navn for p in versjon.parametere), berikelse=berikelse
            )
        except UlovligSql as e:
            if test:
                raise avvis(400, f"SQL-en besto ikke kontrollen: {e}") from None
            log.error("Publisert versjon %s besto ikke SQL-kontrollen: %s", versjon.id, e)
            raise avvis(500, "Spørringen besto ikke SQL-kontrollen; kontakt analytikeren") from None
        if kontrollert.bruker_bruker:
            bundet["bruker"] = bruker.bruker_id

        logget = {k: v for k, v in bundet.items() if k != "bruker"}
        start = time.monotonic()
        try:
            resultat = self._koblinger.hent(versjon).kjor(
                versjon.sql,
                bundet,
                maks_rader=tilgang.maks_rader,
                tidsavbrudd_s=self._i.tidsavbrudd_s,
                kjoring_id=kjoring_id,
            )
        except Tidsavbrudd:
            logg_rad(logget, None, int((time.monotonic() - start) * 1000), "tidsavbrudd")
            self._etter(kjoring_id, test)
            raise Avvist(504, "Spørringen tok for lang tid og ble avbrutt", kjoring_id) from None
        except KoblingsFeil as e:
            log.error("Kjøring %s feilet mot plattformen: %s", kjoring_id, e)
            logg_rad(logget, None, int((time.monotonic() - start) * 1000), "feil")
            self._etter(kjoring_id, test)
            raise Avvist(502, "Datavarehuset svarte med en feil", kjoring_id) from None

        # Logges før svaret gis: uten loggrad, ingen data.
        logg_rad(logget, len(resultat.rader), int((time.monotonic() - start) * 1000), "ok")
        self._etter(kjoring_id, test)
        return Svar(
            kjoring_id=kjoring_id,
            kolonner=resultat.kolonner,
            rader=[list(r) for r in resultat.rader],
            avkortet=resultat.avkortet,
            antall_rader=len(resultat.rader),
            ugyldige_nokler=ugyldige,
            kolonnetyper=kolonnetyper(resultat.kolonner, resultat.rader),
        )

    def _etter(self, kjoring_id: uuid.UUID, test: bool) -> None:
        """Etter at kjøringen er logget: avviksreglene (ikke for testkjøringer). En feil her skal aldri
        stoppe kjøringen; den logges og meldes som avvik neste gang reglene kjøres."""
        if test or self.etter_kjoring is None:
            return
        try:
            self.etter_kjoring(kjoring_id)
        except Exception:
            log.exception("Avviksreglene feilet for kjøring %s", kjoring_id)

    def _logg(
        self,
        kjoring_id: uuid.UUID,
        bruker: Bruker,
        versjon: Versjon,
        parametre: dict[str, Any],
        formaal: str | None,
        antall_rader: int | None,
        varighet_ms: int | None,
        status: str,
        sql_hash: str,
        grunn: str | None = None,
        test: bool = False,
    ) -> None:
        logg.skriv(
            self._metadata,
            logg.NyKjoring(
                kjoring_id=kjoring_id,
                bruker_id=bruker.bruker_id,
                bruker=bruker.bruker,
                versjon_id=versjon.id,
                parametre=parametre,
                formaal=formaal,
                antall_rader=antall_rader,
                varighet_ms=varighet_ms,
                status=status,
                sql_hash=sql_hash,
                grunn=grunn,
                test=test,
            ),
            self._i.logg_nokkelring,
        )


__all__ = ["Avvist", "Kjoremotor", "Koblingslager", "Svar", "bind_parametre"]
