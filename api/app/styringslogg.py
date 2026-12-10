"""Styringsloggen: hvem som har søkt i, eksportert og verifisert revisjonsloggen (fase 3).

Den som ser i loggen over fødselsnumre, skal selv være logget. Samme mønster som `kjoring`:
tabellen er bare tillegg (trigger), og radene er lenket i en egen hash-kjede med HMAC-SHA256 og
loggnøkkelen (B15). Hash-utvalget (versjon 1) er kanonisk JSON av:

| Nøkkel | Verdi |
| --- | --- |
| `kjede` | `"styringslogg"` (skiller kjeden fra `kjoring`, som bruker samme nøkkel) |
| `v` | `1` |
| `tid` | UTC, ISO 8601 med mikrosekunder |
| `bruker_id`, `bruker` | den som gjorde det |
| `handling` | `logg_sok`, `logg_eksport`, `logg_verifisering`, `statistikk`, `avvik_sok`, `avvik_behandlet`, `styringslogg_sok`, `overvaket_endret` |
| `detaljer` | filteret som ble brukt eller ID-en til det som ble behandlet (aldri resultatdata) |
| `antall_rader` | antall rader i svaret, eller null |
| `forrige_hash` | `hash` på raden før, eller 64 nuller |

Raden skrives **før** svaret gis, som for kjøringer.
"""

from __future__ import annotations

import hmac
import json
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Engine, text

from .logg import MAKS_FEIL, NULLHASH, Verifisering, hmac_hex, rens, til_loggverdi
from .palogging import Bruker

HASH_VERSJON = 1
# Advisory lock for kjeden: «datastyr» som tall. Ulik nøkkelen til `kjoring`.
LAAS_NOKKEL = 0x6461746173747972


def _tid_tekst(tid: datetime) -> str:
    return tid.astimezone(UTC).isoformat(timespec="microseconds")


def beregn_hash(rad: Mapping[str, Any], nokkel: bytes) -> str:
    if rad.get("hash_versjon", HASH_VERSJON) != HASH_VERSJON:
        raise ValueError(f"ukjent hash-versjon {rad.get('hash_versjon')}")
    return hmac_hex(
        nokkel,
        {
            "kjede": "styringslogg",
            "v": HASH_VERSJON,
            "tid": _tid_tekst(rad["tid"]),
            "bruker_id": rad["bruker_id"],
            "bruker": rad["bruker"],
            "handling": rad["handling"],
            "detaljer": rad["detaljer"],
            "antall_rader": rad["antall_rader"],
            "forrige_hash": rad["forrige_hash"],
        },
    )


def _trygg(detaljer: Mapping[str, Any]) -> dict[str, Any]:
    """Bare tekst, lister av tekst og null, som i `kjoring.parametre`, så JSONB ikke endrer hashen."""
    return {rens(str(k)): til_loggverdi(v) for k, v in detaljer.items() if v is not None}


def skriv(
    engine: Engine,
    bruker: Bruker,
    handling: str,
    detaljer: Mapping[str, Any],
    antall_rader: int | None,
    nokkel: bytes,
) -> None:
    rad: dict[str, Any] = {
        "tid": datetime.now(UTC),
        "bruker_id": rens(bruker.bruker_id),
        "bruker": rens(bruker.bruker),
        "handling": handling,
        "detaljer": _trygg(detaljer),
        "antall_rader": antall_rader,
        "hash_versjon": HASH_VERSJON,
    }
    with engine.begin() as conn:
        conn.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": LAAS_NOKKEL})
        forrige = conn.execute(
            text("SELECT hash FROM styringslogg ORDER BY id DESC LIMIT 1")
        ).scalar_one_or_none()
        rad["forrige_hash"] = forrige or NULLHASH
        rad["hash"] = beregn_hash(rad, nokkel)
        conn.execute(
            text(
                "INSERT INTO styringslogg (tid, bruker_id, bruker, handling, detaljer, antall_rader, hash_versjon, "
                "forrige_hash, hash) VALUES (:tid, :bruker_id, :bruker, :handling, CAST(:d AS jsonb), :antall_rader, "
                ":hash_versjon, :forrige_hash, :hash)"
            ),
            {**rad, "d": json.dumps(rad["detaljer"], ensure_ascii=False)},
        )


def verifiser(engine: Engine, nokkel: bytes) -> Verifisering:
    forrige = NULLHASH
    antall = 0
    feil: list[dict[str, Any]] = []
    feil_totalt = 0
    with engine.connect() as conn:
        rader = conn.execution_options(yield_per=1000).execute(
            text(
                "SELECT id, tid, bruker_id, bruker, handling, detaljer, antall_rader, hash_versjon, forrige_hash, hash "
                "FROM styringslogg ORDER BY id"
            )
        )
        for rad in rader.mappings():
            antall += 1
            grunner = []
            if rad["forrige_hash"] != forrige:
                grunner.append(
                    "brudd i kjeden: forrige_hash stemmer ikke med raden før (rad slettet eller satt inn)"
                )
            if rad["hash_versjon"] != HASH_VERSJON:
                grunner.append(f"ukjent hash-versjon {rad['hash_versjon']}: raden kan ikke verifiseres")
            elif not hmac.compare_digest(beregn_hash(rad, nokkel), rad["hash"]):
                grunner.append("innholdet er endret: hashen stemmer ikke med feltene")
            for g in grunner:
                feil_totalt += 1
                if len(feil) < MAKS_FEIL:
                    feil.append({"id": rad["id"], "feil": g})
            forrige = rad["hash"]
    return Verifisering(
        ok=feil_totalt == 0, antall=antall, siste_hash=forrige, feil=feil, feil_totalt=feil_totalt
    )
