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
| `handling` | `logg_sok`, `logg_eksport`, `logg_verifisering`, `statistikk`, `avvik_sok`, `avvik_behandlet`, `styringslogg_sok`, `overvaket_endret`, `sql_test`, `tilgang_gitt`, `tilgang_endret`, `tilgang_fjernet` |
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

from sqlalchemy import Connection, Engine, text

from .logg import MAKS_FEIL, NULLHASH, PeriodeStatus, Verifisering, hmac_hex, rens, til_loggverdi
from .loggperiode import sikre_apen_periode
from .nokkelring import Nokkelring, som_nokkelring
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


def _trygg_verdi(verdi: Any) -> Any:
    if isinstance(verdi, Mapping):
        return {rens(str(k)): _trygg_verdi(v) for k, v in verdi.items() if v is not None}
    if isinstance(verdi, list | tuple):
        return [_trygg_verdi(v) for v in verdi]
    return til_loggverdi(verdi)


def _trygg(detaljer: Mapping[str, Any]) -> dict[str, Any]:
    """Bare tekst, lister av tekst, enkle objekter og null, så JSONB ikke endrer hashen."""
    return {rens(str(k)): _trygg_verdi(v) for k, v in detaljer.items() if v is not None}


def skriv_paa_tilkobling(
    conn: Connection,
    bruker: Bruker,
    handling: str,
    detaljer: Mapping[str, Any],
    antall_rader: int | None,
    nokkel: bytes | Nokkelring,
    *,
    tid: datetime | None = None,
) -> None:
    """Skriver en styringsloggrad i kallerens transaksjon."""
    ring = som_nokkelring(nokkel)
    tidspunkt = tid or datetime.now(UTC)
    rad: dict[str, Any] = {
        "tid": tidspunkt,
        "bruker_id": rens(bruker.bruker_id),
        "bruker": rens(bruker.bruker),
        "handling": handling,
        "detaljer": _trygg(detaljer),
        "antall_rader": antall_rader,
        "hash_versjon": HASH_VERSJON,
    }
    conn.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": LAAS_NOKKEL})
    forrige = conn.execute(
        text("SELECT hash FROM styringslogg ORDER BY id DESC LIMIT 1")
    ).scalar_one_or_none()
    if forrige is None:
        forrige = conn.execute(
            text(
                "SELECT siste_hash FROM logg_periode "
                "WHERE kjede = 'styringslogg' AND siste_hash IS NOT NULL ORDER BY id DESC LIMIT 1"
            )
        ).scalar_one_or_none()
    forrige_hash = forrige or NULLHASH
    periode_id = sikre_apen_periode(conn, "styringslogg", ring, forrige_hash, tidspunkt)
    rad["forrige_hash"] = forrige_hash
    rad["periode_id"] = periode_id
    rad["hash"] = beregn_hash(rad, ring.aktiv_nokkel)
    conn.execute(
        text(
            "INSERT INTO styringslogg (tid, bruker_id, bruker, handling, detaljer, antall_rader, hash_versjon, "
            "periode_id, forrige_hash, hash) VALUES (:tid, :bruker_id, :bruker, :handling, CAST(:d AS jsonb), "
            ":antall_rader, :hash_versjon, :periode_id, :forrige_hash, :hash)"
        ),
        {**rad, "d": json.dumps(rad["detaljer"], ensure_ascii=False)},
    )


def skriv(
    engine: Engine,
    bruker: Bruker,
    handling: str,
    detaljer: Mapping[str, Any],
    antall_rader: int | None,
    nokkel: bytes | Nokkelring,
    *,
    tid: datetime | None = None,
) -> None:
    with engine.begin() as conn:
        skriv_paa_tilkobling(conn, bruker, handling, detaljer, antall_rader, nokkel, tid=tid)


def verifiser(engine: Engine, nokkel: bytes | Nokkelring) -> Verifisering:
    ring = som_nokkelring(nokkel)
    forrige = NULLHASH
    antall = 0
    feil: list[dict[str, Any]] = []
    feil_totalt = 0

    def meld(rad_id: int | None, grunn: str) -> None:
        nonlocal feil_totalt
        feil_totalt += 1
        if len(feil) < MAKS_FEIL:
            feil.append({"id": rad_id, "feil": grunn})

    _SELECT_ALLE = (
        "SELECT id, tid, bruker_id, bruker, handling, detaljer, antall_rader, hash_versjon, "
        "periode_id, forrige_hash, hash FROM styringslogg ORDER BY id"
    )

    with engine.connect() as conn:
        perioder = (
            conn.execute(
                text(
                    "SELECT id, periode, nokkel_id, status, antall_rader, start_hash, siste_hash "
                    "FROM logg_periode WHERE kjede = 'styringslogg' ORDER BY id"
                )
            )
            .mappings()
            .all()
        )
        periode_kart = {int(p["id"]): p for p in perioder}
        p_antall: dict[int, int] = {int(p["id"]): 0 for p in perioder}
        p_siste: dict[int, str] = {int(p["id"]): p["start_hash"] for p in perioder}
        p_ok: dict[int, bool] = {int(p["id"]): True for p in perioder}
        manglende_meldt: set[int] = set()

        for p in perioder:
            if p["status"] != "slettet":
                break
            pid = int(p["id"])
            if p["start_hash"] != forrige:
                p_ok[pid] = False
                meld(None, f"brudd i kjeden ved start av periode {p['periode']}: start_hash stemmer ikke")
            forrige = p["siste_hash"]

        rader = conn.execution_options(yield_per=1000).execute(text(_SELECT_ALLE))
        for rad in rader.mappings():
            antall += 1
            pid_ra = rad["periode_id"]
            pid = int(pid_ra) if pid_ra is not None else None
            p_rad = periode_kart.get(pid) if pid is not None else None

            if p_rad is not None and p_rad["status"] == "slettet":
                p_ok[pid] = False  # type: ignore[index]
                meld(rad["id"], f"rad tilhører slettet periode {p_rad['periode']}")

            nokkel_bytes = ring.hent(p_rad["nokkel_id"]) if p_rad is not None else ring.aktiv_nokkel

            if rad["forrige_hash"] != forrige:
                if pid is not None:
                    p_ok[pid] = False
                meld(
                    rad["id"],
                    "brudd i kjeden: forrige_hash stemmer ikke med raden før (rad slettet eller satt inn)",
                )
            if nokkel_bytes is None:
                if pid is not None:
                    p_ok[pid] = False
                    if pid not in manglende_meldt:
                        manglende_meldt.add(pid)
                        meld(
                            None,
                            f"mangler nøkkel for nøkkel-ID {p_rad['nokkel_id']!r} i periode {p_rad['periode']}",  # type: ignore[index]
                        )
            elif rad["hash_versjon"] != HASH_VERSJON:
                if pid is not None:
                    p_ok[pid] = False
                meld(rad["id"], f"ukjent hash-versjon {rad['hash_versjon']}: raden kan ikke verifiseres")
            elif not hmac.compare_digest(beregn_hash(rad, nokkel_bytes), rad["hash"]):
                if pid is not None:
                    p_ok[pid] = False
                meld(rad["id"], "innholdet er endret: hashen stemmer ikke med feltene")

            forrige = rad["hash"]
            if pid is not None and pid in p_antall:
                p_antall[pid] += 1
                p_siste[pid] = forrige

        perioder_ut: list[PeriodeStatus] = []
        for p in perioder:
            pid = int(p["id"])
            if p["status"] == "slettet":
                perioder_ut.append(
                    PeriodeStatus(
                        periode=p["periode"],
                        nokkel_id=p["nokkel_id"],
                        status="slettet",
                        antall_rader=int(p["antall_rader"]),
                        siste_hash=p["siste_hash"],
                        ok=p_ok[pid],
                    )
                )
                continue
            if p["status"] == "avsluttet":
                if p_antall[pid] != int(p["antall_rader"]) or p_siste[pid] != p["siste_hash"]:
                    p_ok[pid] = False
                    meld(
                        None, f"kontrollpunktet for avsluttet periode {p['periode']} stemmer ikke med radene"
                    )
            perioder_ut.append(
                PeriodeStatus(
                    periode=p["periode"],
                    nokkel_id=p["nokkel_id"],
                    status=p["status"],
                    antall_rader=p_antall[pid],
                    siste_hash=p_siste[pid],
                    ok=p_ok[pid],
                )
            )
    return Verifisering(
        ok=feil_totalt == 0,
        antall=antall,
        siste_hash=forrige,
        feil=feil,
        feil_totalt=feil_totalt,
        perioder=perioder_ut,
    )
