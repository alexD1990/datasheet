"""Koblinger til datavarehus. All plattformspesifikk kode ligger her (se `docs/arkitektur.md`)."""

from __future__ import annotations

import os
import re
from collections.abc import Mapping

from .databricks import DatabricksKobling
from .grensesnitt import Kobling, KoblingsFeil, Resultat, Tidsavbrudd
from .postgres import PostgresKobling

KOBLINGER: dict[str, type[Kobling]] = {"postgres": PostgresKobling, "databricks": DatabricksKobling}

# hemmelighet_ref må peke på en variabel med dette prefikset, så en kobling i katalogen aldri kan
# peke på API-ets egne hemmeligheter (for eksempel adressen til metadatabasen).
HEMMELIGHET_PREFIKS = "DATASHEET_KOBLING_"
_HEMMELIGHET = re.compile(r"^DATASHEET_KOBLING_[A-Z0-9_]+$")

__all__ = [
    "HEMMELIGHET_PREFIKS",
    "KOBLINGER",
    "Kobling",
    "KoblingsFeil",
    "Resultat",
    "Tidsavbrudd",
    "lag_kobling",
]


def lag_kobling(dialekt: str, hemmelighet_ref: str, miljo: Mapping[str, str] | None = None) -> Kobling:
    """Lager koblingen. Adressen (med passord eller token) leses fra miljøvariabelen
    `hemmelighet_ref` peker på, aldri fra metadatabasen."""
    try:
        klasse = KOBLINGER[dialekt]
    except KeyError:
        raise KoblingsFeil(f"ukjent dialekt {dialekt!r}") from None
    if not _HEMMELIGHET.match(hemmelighet_ref):
        raise KoblingsFeil(f"hemmelighet_ref må starte med {HEMMELIGHET_PREFIKS} og bare ha A–Z, 0–9 og _")
    url = (miljo if miljo is not None else os.environ).get(hemmelighet_ref)
    if not url:
        raise KoblingsFeil(f"miljøvariabelen {hemmelighet_ref} er ikke satt")
    return klasse(url)
