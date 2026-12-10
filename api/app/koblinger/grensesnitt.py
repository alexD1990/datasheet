"""Grensesnittet alle koblinger implementerer (se `docs/arkitektur.md`).

| Ansvar | Her |
| --- | --- |
| Pålogging | `url` leses fra miljøvariabelen `kobling.hemmelighet_ref` peker på |
| Dialekt | `dialekt`: sqlglot-dialekten SQL-en kontrolleres med |
| Binding | `_forbered()`: bundne parametere, nøkkellisten i bolker (`nokkel_bolk`) der det trengs |
| Grenser | `_start()`: skrivebeskyttet og tidsavbrudd; radgrensen: henter én rad mer enn grensen |
| Merking | kjørings-ID-en som merkelapp på plattformens måte |

Parametere bindes alltid med SQLAlchemy. Ingen SQL settes sammen av brukerdata.
"""

from __future__ import annotations

import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, ClassVar

from sqlalchemy import Connection, Engine, create_engine, text
from sqlalchemy.exc import DBAPIError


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
        self._url = url
        self._engine: Engine | None = None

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
            except DBAPIError as e:
                if self._er_tidsavbrudd(e):
                    raise Tidsavbrudd(str(e.orig)) from e
                raise KoblingsFeil(str(e.orig)) from e
            finally:
                trans.rollback()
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
