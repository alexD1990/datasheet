"""Tilgang til en spørring: grupper fra tokenet mot `tilgang`-tabellen (B1, B10).

Tilgang gis til grupper, aldri enkeltpersoner. Er brukeren med i flere grupper som har tilgang,
gjelder den rauseste: formål kreves bare hvis alle gruppene krever det, og radgrensen er den
høyeste.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import Connection, text


@dataclass(frozen=True)
class Tilgang:
    krever_formaal: bool
    maks_rader: int


def effektiv_tilgang(conn: Connection, sporring_id: int, grupper: Sequence[str]) -> Tilgang | None:
    rad = conn.execute(
        text(
            "SELECT bool_and(krever_formaal), max(maks_rader), count(*) FROM tilgang "
            "WHERE sporring_id = :s AND ad_gruppe = ANY(:g)"
        ),
        {"s": sporring_id, "g": list(grupper)},
    ).one()
    if not rad[2]:
        return None
    return Tilgang(krever_formaal=bool(rad[0]), maks_rader=int(rad[1]))


@dataclass(frozen=True)
class Telling:
    utforte: int  # ok, feil og tidsavbrudd: teller mot maks_kjoringer_per_time
    avviste: int  # avvist: teller mot maks_avviste_per_time


def tell_kjoringer(conn: Connection, bruker_id: str, siden: datetime) -> Telling:
    """Brukerens kjøringer i loggen etter `siden`, delt i utførte og avviste."""
    rad = conn.execute(
        text(
            "SELECT count(*) FILTER (WHERE status <> 'avvist'), count(*) FILTER (WHERE status = 'avvist') "
            "FROM kjoring WHERE bruker_id = :b AND tid > :siden"
        ),
        {"b": bruker_id, "siden": siden},
    ).one()
    return Telling(utforte=int(rad[0]), avviste=int(rad[1]))
