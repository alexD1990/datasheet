"""Tilgang til en spørring: grupper fra tokenet mot `tilgang`-tabellen (B1, B10).

Tilgang gis til grupper, aldri enkeltpersoner. Er brukeren med i flere grupper som har tilgang,
gjelder den rauseste: formål kreves bare hvis alle gruppene krever det, og radgrensen er den
høyeste.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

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


def kjoringer_siste_time(conn: Connection, bruker_id: str) -> int:
    """Alle kjøringer brukeren har startet siste time, også avviste, telt i loggen."""
    return conn.execute(
        text("SELECT count(*) FROM kjoring WHERE bruker_id = :b AND tid > now() - interval '1 hour'"),
        {"b": bruker_id},
    ).scalar_one()
