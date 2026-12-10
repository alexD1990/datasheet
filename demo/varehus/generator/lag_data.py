"""Skriver det syntetiske datasettet fra kontoscript-generatoren som CSV-filer, én per tabell.

Kjøres når bildet bygges: `python lag_data.py <mappe>`. Postgres leser filene med COPY ved
første oppstart (se `sql/02_data.sql`). Samme frø gir alltid samme data.
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

from kontoscript.generator import TABELLER, lag_datasett


def skriv_csv(mappe: Path) -> dict[str, int]:
    mappe.mkdir(parents=True, exist_ok=True)
    datasett = lag_datasett()
    antall: dict[str, int] = {}
    for tabell, (attributt, kolonner) in TABELLER.items():
        rader = getattr(datasett, attributt)
        with (mappe / f"{tabell}.csv").open("w", newline="", encoding="utf-8") as f:
            skriver = csv.writer(f)
            skriver.writerow(kolonner)
            for rad in rader:
                skriver.writerow(["" if rad[k] is None else rad[k] for k in kolonner])
        antall[tabell] = len(rader)
    return antall


if __name__ == "__main__":
    for tabell, n in skriv_csv(Path(sys.argv[1])).items():
        print(f"{tabell}: {n} rader")
