"""Grensesnittet alle koblinger implementerer (se `docs/arkitektur.md`).

| Ansvar | Her |
| --- | --- |
| Pålogging | `url` leses fra miljøvariabelen `kobling.hemmelighet_ref` peker på |
| Dialekt | `dialekt`: sqlglot-dialekten SQL-en kontrolleres med |
| Binding | `_forbered()`: bundne parametere, nøkkellisten i bolker (`nokkel_bolk`) der det trengs |
| Grenser | `_start()`: skrivebeskyttet og tidsavbrudd; radgrensen: henter én rad mer enn grensen |
| Merking | kjørings-ID-en som merkelapp på plattformens måte |

Parametere bindes alltid med SQLAlchemy. Ingen SQL settes sammen av brukerdata.

**Hemmeligheter i adressen** (passord, Databricks-token) skal aldri havne i feilmeldinger, loggen
eller `repr`. Adressen tolkes når koblingen lages, og en adresse som ikke kan tolkes, gir en
melding uten adressen. Hemmeligheten må stå som passord i adressen, ikke i spørrestrengen
(SQLAlchemy skjuler bare passordet). Alle feil fra plattformen og driveren vaskes for hemmeligheten
før de går videre, og den opprinnelige feilen henges ikke på (`from None`), så den ikke kommer
med i en traceback.
"""

from __future__ import annotations

import re
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, ClassVar
from urllib.parse import quote, quote_plus

from sqlalchemy import URL, Connection, Engine, create_engine, make_url, text
from sqlalchemy.exc import DBAPIError

# Navn i spørrestrengen som kan bære en hemmelighet. Slike adresser avvises.
_HEMMELIG_NAVN = re.compile(r"token|secret|password|passwd|pwd|key|credential", re.IGNORECASE)
SKJULT = "***"


class KoblingsFeil(RuntimeError):
    """Plattformen svarte med en feil. Meldingen kan inneholde detaljer og skal bare til loggen."""


class Tidsavbrudd(KoblingsFeil):
    """Spørringen brukte lengre tid enn tidsavbruddet."""


@dataclass(frozen=True)
class Resultat:
    kolonner: list[str]
    rader: list[tuple[Any, ...]]
    avkortet: bool
    # SQL-tekstene som faktisk ble sendt til plattformen (én per bolk), med merkelapp og omskriving.
    # Bare til feilsøking og tester; sql_hash i loggen er hashen av versjonens SQL.
    sql_tekster: list[str]


class Kobling(ABC):
    dialekt: ClassVar[str]
    # Største antall nøkler per spørring. None: hele listen bindes som én parameter.
    nokkel_bolk: ClassVar[int | None] = None

    def __init__(self, url: str) -> None:
        try:
            self._url: URL = make_url(url)
        except Exception:  # noqa: BLE001  # meldingen kan inneholde adressen
            raise KoblingsFeil("adressen til datakilden kan ikke tolkes") from None
        if hemmelige := sorted(k for k in self._url.query if _HEMMELIG_NAVN.search(k)):
            raise KoblingsFeil(
                f"adressen har hemmeligheter i spørrestrengen ({', '.join(hemmelige)}); "
                "legg tokenet eller passordet som passord i adressen"
            )
        self._hemmeligheter = tuple(
            h for h in {self._url.password, *(str(v) for v in self._url.query.values())} if h and len(h) >= 4
        )
        self._engine: Engine | None = None

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self._url!r})"

    def vask(self, tekst: str) -> str:
        """Fjerner hemmelighetene i adressen fra en tekst (feilmelding fra plattform eller driver)."""
        for h in self._hemmeligheter:
            for form in {h, quote(h, safe=""), quote_plus(h)}:
                tekst = tekst.replace(form, SKJULT)
        return tekst

    @property
    def engine(self) -> Engine:
        if self._engine is None:
            self._engine = create_engine(self._url, **self._engine_valg())
        return self._engine

    def lukk(self) -> None:
        if self._engine is not None:
            self._engine.dispose()

    def _engine_valg(self) -> dict[str, Any]:
        return {"pool_pre_ping": True}

    @abstractmethod
    def _start(self, conn: Connection, tidsavbrudd_s: float, kjoring_id: uuid.UUID) -> None:
        """Gjør transaksjonen skrivebeskyttet, setter tidsavbrudd og merker økten."""

    def _forbered(
        self, sql: str, parametre: dict[str, Any], kjoring_id: uuid.UUID
    ) -> tuple[str, dict[str, Any]]:
        """SQL-teksten og parameterne slik de sendes til plattformen."""
        return sql, parametre

    def _er_tidsavbrudd(self, feil: DBAPIError) -> bool:
        return False

    def kjor(
        self,
        sql: str,
        parametre: dict[str, Any],
        *,
        maks_rader: int,
        tidsavbrudd_s: float,
        kjoring_id: uuid.UUID,
    ) -> Resultat:
        """Kjører en kontrollert SELECT. Henter høyst `maks_rader` + 1 rader for å vite om svaret
        er avkortet. Transaksjonen rulles alltid tilbake."""
        bolker = self._bolker(parametre)
        kolonner: list[str] = []
        rader: list[tuple[Any, ...]] = []
        tekster: list[str] = []
        try:
            with self.engine.connect() as conn:
                trans = conn.begin()
                try:
                    self._start(conn, tidsavbrudd_s, kjoring_id)
                    for bolk in bolker:
                        tekst, bundet = self._forbered(sql, bolk, kjoring_id)
                        tekster.append(tekst)
                        res = conn.execute(text(tekst), bundet)
                        kolonner = list(res.keys())
                        rader.extend(tuple(r) for r in res.fetchmany(maks_rader + 1 - len(rader)))
                        res.close()
                        if len(rader) > maks_rader:
                            break
                finally:
                    trans.rollback()
        except KoblingsFeil as e:
            raise type(e)(self.vask(str(e))) from None
        except DBAPIError as e:
            # Bare feilen fra driveren: str(e) har også SQL-en og parameterne (nøkler, fnr).
            melding = self.vask(f"{type(e.orig).__name__}: {e.orig}")
            if self._er_tidsavbrudd(e):
                raise Tidsavbrudd(melding) from None
            raise KoblingsFeil(melding) from None
        except Exception as e:  # noqa: BLE001  # driverfeil utenom DBAPI, f.eks. ved pålogging
            raise KoblingsFeil(self.vask(f"{type(e).__name__}: {e}")) from None
        return Resultat(
            kolonner=kolonner,
            rader=rader[:maks_rader],
            avkortet=len(rader) > maks_rader,
            sql_tekster=tekster,
        )

    def _bolker(self, parametre: dict[str, Any]) -> list[dict[str, Any]]:
        nokler = parametre.get("nokler")
        if nokler is None or self.nokkel_bolk is None:
            return [parametre]
        return [
            {**parametre, "nokler": nokler[i : i + self.nokkel_bolk]}
            for i in range(0, len(nokler), self.nokkel_bolk)
        ]
