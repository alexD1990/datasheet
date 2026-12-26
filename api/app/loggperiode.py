"""Loggperioder, kontrollpunkter og sikker sletting av utløpte perioder (B14, B15, B26, B27).

Begge kjedene (`kjoring` og `styringslogg`) deles i kalendermåneder (UTC `YYYY-MM`). Hver periode
lagrer `nokkel_id` (aldri selve nøkkelen) og avsluttes med et kontrollpunkt (`antall_rader`,
`siste_hash`) som blir liggende i `logg_periode` også etter at utløpte rader er slettet.

Kontrollpunkter skrives som enkeltlinjes JSON til stdout (via loggeren `datasheet.kontrollpunkt`)
uten personopplysninger, slik at kundens logginnsamling i sikker sone kan lagre en kopi utenfor
metadatabasen (B15, B23).
"""

from __future__ import annotations

import json
import logging
import sys
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal

from sqlalchemy import Connection, Engine, text

from .nokkelring import Nokkelring

KjedeNavn = Literal["kjoring", "styringslogg"]

LAAS_KJORING = 0x6461746173686565
LAAS_STYRINGSLOGG = 0x6461746173747972
NULLHASH = "0" * 64

kontrollpunkt_logg = logging.getLogger("datasheet.kontrollpunkt")


def _laas_for(kjede: KjedeNavn) -> int:
    return LAAS_KJORING if kjede == "kjoring" else LAAS_STYRINGSLOGG


def maned_tekst(tid: datetime) -> str:
    return tid.astimezone(UTC).strftime("%Y-%m")


def _neste_periodenavn(conn: Connection, kjede: KjedeNavn, maned: str) -> str:
    eksisterende = set(
        conn.execute(
            text("SELECT periode FROM logg_periode WHERE kjede = :k AND periode LIKE :p"),
            {"k": kjede, "p": f"{maned}%"},
        ).scalars()
    )
    if maned not in eksisterende:
        return maned
    n = 1
    while f"{maned}-r{n}" in eksisterende:
        n += 1
    return f"{maned}-r{n}"


def kontrollpunkt_json(
    *,
    kjede: KjedeNavn,
    periode: str,
    nokkel_id: str,
    status: str,
    antall_rader: int,
    siste_hash: str,
    tid: datetime | None = None,
) -> dict[str, Any]:
    """Bygger et kontrollpunktobjekt uten personopplysninger (B15, B23)."""
    return {
        "type": "kontrollpunkt",
        "kjede": kjede,
        "periode": periode,
        "nokkel_id": nokkel_id,
        "status": status,
        "antall_rader": antall_rader,
        "siste_hash": siste_hash,
        "tid": (tid or datetime.now(UTC)).astimezone(UTC).isoformat(timespec="microseconds"),
    }


def skriv_kontrollpunkt(
    *,
    kjede: KjedeNavn,
    periode: str,
    nokkel_id: str,
    status: str,
    antall_rader: int,
    siste_hash: str,
    tid: datetime | None = None,
    til_stdout: bool = True,
) -> dict[str, Any]:
    """Skriver kontrollpunktet som én JSON-linje til stdout og til loggeren `datasheet.kontrollpunkt`."""
    obj = kontrollpunkt_json(
        kjede=kjede,
        periode=periode,
        nokkel_id=nokkel_id,
        status=status,
        antall_rader=antall_rader,
        siste_hash=siste_hash,
        tid=tid,
    )
    linje = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    kontrollpunkt_logg.info(linje)
    if til_stdout:
        sys.stdout.write(linje + "\n")
        sys.stdout.flush()
    return obj


def _avslutt_rad(conn: Connection, kjede: KjedeNavn, rad: Any, na: datetime) -> dict[str, Any]:
    """Lukker en åpen `logg_periode`-rad i pågående transaksjon (under advisory lock)."""
    stat_sql = (
        "SELECT count(*) AS antall, min(id) AS forste, max(id) AS siste FROM kjoring WHERE periode_id = :pid"
        if kjede == "kjoring"
        else "SELECT count(*) AS antall, min(id) AS forste, max(id) AS siste FROM styringslogg WHERE periode_id = :pid"
    )
    hash_sql = (
        "SELECT hash FROM kjoring WHERE id = :id"
        if kjede == "kjoring"
        else "SELECT hash FROM styringslogg WHERE id = :id"
    )
    stat = conn.execute(text(stat_sql), {"pid": rad["id"]}).mappings().one()
    antall = int(stat["antall"])
    if stat["siste"] is not None:
        siste_hash = conn.execute(text(hash_sql), {"id": stat["siste"]}).scalar_one()
    else:
        siste_hash = rad["start_hash"]
    conn.execute(
        text(
            "UPDATE logg_periode SET status = 'avsluttet', avsluttet = :na, "
            "forste_id = :forste, siste_id = :siste, antall_rader = :antall, siste_hash = :sh "
            "WHERE id = :pid"
        ),
        {
            "na": na,
            "forste": stat["forste"],
            "siste": stat["siste"],
            "antall": antall,
            "sh": siste_hash,
            "pid": rad["id"],
        },
    )
    return skriv_kontrollpunkt(
        kjede=kjede,
        periode=rad["periode"],
        nokkel_id=rad["nokkel_id"],
        status="avsluttet",
        antall_rader=antall,
        siste_hash=siste_hash,
        tid=na,
    )


def sikre_apen_periode(
    conn: Connection,
    kjede: KjedeNavn,
    nokkelring: Nokkelring,
    forrige_hash: str,
    na: datetime,
) -> int:
    """Returnerer ID til den åpne perioden for `kjede`. Må kalles under kjedens advisory lock.

    Hvis den åpne perioden tilhører en tidligere måned eller en annen `nokkel_id` enn den aktive
    nøkkelen (B27), avsluttes den først med et kontrollpunkt før en ny periode åpnes.
    """
    maned = maned_tekst(na)
    apen = (
        conn.execute(
            text(
                "SELECT id, periode, nokkel_id, start_hash FROM logg_periode "
                "WHERE kjede = :k AND status = 'apen'"
            ),
            {"k": kjede},
        )
        .mappings()
        .one_or_none()
    )

    if apen is not None:
        samme_maned = apen["periode"][:7] == maned
        samme_nokkel = apen["nokkel_id"] == nokkelring.aktiv_id
        if samme_maned and samme_nokkel:
            return int(apen["id"])
        _avslutt_rad(conn, kjede, apen, na)

    nytt_navn = _neste_periodenavn(conn, kjede, maned)
    pid = conn.execute(
        text(
            "INSERT INTO logg_periode (kjede, periode, nokkel_id, status, startet, start_hash) "
            "VALUES (:k, :p, :nid, 'apen', :na, :sh) RETURNING id"
        ),
        {
            "k": kjede,
            "p": nytt_navn,
            "nid": nokkelring.aktiv_id,
            "na": na,
            "sh": forrige_hash,
        },
    ).scalar_one()
    return int(pid)


def avslutt_perioder(
    engine: Engine,
    *,
    tidlig: bool = False,
    na: datetime | None = None,
) -> list[dict[str, Any]]:
    """Avslutter åpne perioder fra tidligere måneder (eller inneværende måned ved `tidlig=True` for
    nødrotasjon, B27) for begge kjedene. Returnerer kontrollpunktene som ble skrevet."""
    tidspunkt = na or datetime.now(UTC)
    maned = maned_tekst(tidspunkt)
    kontrollpunkter: list[dict[str, Any]] = []
    for kjede in ("kjoring", "styringslogg"):
        with engine.begin() as conn:
            conn.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": _laas_for(kjede)})
            apen = (
                conn.execute(
                    text(
                        "SELECT id, periode, nokkel_id, start_hash FROM logg_periode "
                        "WHERE kjede = :k AND status = 'apen'"
                    ),
                    {"k": kjede},
                )
                .mappings()
                .one_or_none()
            )
            if apen is None:
                continue
            if tidlig or apen["periode"][:7] < maned:
                kontrollpunkter.append(_avslutt_rad(conn, kjede, apen, tidspunkt))
    return kontrollpunkter


def send_kontrollpunkter(engine: Engine, *, na: datetime | None = None) -> list[dict[str, Any]]:
    """Skriver nåværende kontrollpunkt for siste periode i begge kjedene som JSON til stdout."""
    tidspunkt = na or datetime.now(UTC)
    ut: list[dict[str, Any]] = []
    with engine.connect() as conn:
        for kjede in ("kjoring", "styringslogg"):
            rad = (
                conn.execute(
                    text(
                        "SELECT id, periode, nokkel_id, status, antall_rader, start_hash, siste_hash "
                        "FROM logg_periode WHERE kjede = :k ORDER BY id DESC LIMIT 1"
                    ),
                    {"k": kjede},
                )
                .mappings()
                .one_or_none()
            )
            count_alle_sql = (
                "SELECT count(*) AS antall FROM kjoring"
                if kjede == "kjoring"
                else "SELECT count(*) AS antall FROM styringslogg"
            )
            siste_alle_sql = (
                "SELECT hash FROM kjoring ORDER BY id DESC LIMIT 1"
                if kjede == "kjoring"
                else "SELECT hash FROM styringslogg ORDER BY id DESC LIMIT 1"
            )
            count_pid_sql = (
                "SELECT count(*) FROM kjoring WHERE periode_id = :pid"
                if kjede == "kjoring"
                else "SELECT count(*) FROM styringslogg WHERE periode_id = :pid"
            )
            siste_pid_sql = (
                "SELECT hash FROM kjoring WHERE periode_id = :pid ORDER BY id DESC LIMIT 1"
                if kjede == "kjoring"
                else "SELECT hash FROM styringslogg WHERE periode_id = :pid ORDER BY id DESC LIMIT 1"
            )
            if rad is None:
                stat = conn.execute(text(count_alle_sql)).scalar_one()
                siste = conn.execute(text(siste_alle_sql)).scalar_one_or_none()
                ut.append(
                    skriv_kontrollpunkt(
                        kjede=kjede,
                        periode="uten-periode",
                        nokkel_id="default",
                        status="apen",
                        antall_rader=int(stat),
                        siste_hash=siste or NULLHASH,
                        tid=tidspunkt,
                    )
                )
                continue
            if rad["status"] == "apen":
                antall = int(conn.execute(text(count_pid_sql), {"pid": rad["id"]}).scalar_one())
                siste = conn.execute(text(siste_pid_sql), {"pid": rad["id"]}).scalar_one_or_none()
                siste_hash = siste or rad["start_hash"]
            else:
                antall = int(rad["antall_rader"])
                siste_hash = rad["siste_hash"] or rad["start_hash"]
            ut.append(
                skriv_kontrollpunkt(
                    kjede=kjede,
                    periode=rad["periode"],
                    nokkel_id=rad["nokkel_id"],
                    status=rad["status"],
                    antall_rader=antall,
                    siste_hash=siste_hash,
                    tid=tidspunkt,
                )
            )
    return ut


def _grensemaned(na: datetime, lagringstid_maneder: int) -> str:
    """Returnerer `YYYY-MM` som er `lagringstid_maneder` kalendermåneder før `na` (UTC)."""
    u = na.astimezone(UTC)
    totalt = u.year * 12 + (u.month - 1) - lagringstid_maneder
    ar, mnd0 = divmod(totalt, 12)
    return f"{ar:04d}-{mnd0 + 1:02d}"


@dataclass(frozen=True)
class SlettetPeriode:
    kjede: KjedeNavn
    periode: str
    antall_rader: int
    antall_avvik: int


@dataclass(frozen=True)
class BlokkertPeriode:
    kjede: KjedeNavn
    periode: str
    grunn: str


@dataclass
class SlettResultat:
    slettet: list[SlettetPeriode] = field(default_factory=list)
    blokkert: list[BlokkertPeriode] = field(default_factory=list)


def slett_utlopte_perioder(
    engine: Engine,
    lagringstid_maneder: int | None,
    *,
    na: datetime | None = None,
) -> SlettResultat:
    """Sletter avsluttede perioder eldre enn `lagringstid_maneder` (B26).

    - Uten lagringstid (`None`) slettes ingenting.
    - Har en `kjoring`-periode ubehandlede avvik, stoppes slettingen for den perioden med en
      tydelig melding (B26).
    - Må kjøres av `datasheet_vedlikehold` (eller eier); `datasheet_api` har ikke DELETE-rettighet.
    """
    res = SlettResultat()
    if lagringstid_maneder is None:
        return res
    if lagringstid_maneder < 1:
        raise ValueError("lagringstid må være minst 1 måned")

    tidspunkt = na or datetime.now(UTC)
    grense = _grensemaned(tidspunkt, lagringstid_maneder)

    for kjede in ("kjoring", "styringslogg"):
        with engine.connect() as conn:
            kandidater = (
                conn.execute(
                    text(
                        "SELECT id, periode, nokkel_id, antall_rader, siste_hash "
                        "FROM logg_periode WHERE kjede = :k AND status = 'avsluttet' ORDER BY id"
                    ),
                    {"k": kjede},
                )
                .mappings()
                .all()
            )
        for p in kandidater:
            if p["periode"][:7] >= grense:
                continue
            with engine.begin() as conn:
                conn.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": _laas_for(kjede)})
                antall_avvik = 0
                if kjede == "kjoring":
                    ubehandlede = int(
                        conn.execute(
                            text(
                                "SELECT count(*) FROM avvik a "
                                "JOIN kjoring k ON k.id = a.kjoring_id "
                                "WHERE k.periode_id = :pid AND a.behandlet IS NULL"
                            ),
                            {"pid": p["id"]},
                        ).scalar_one()
                    )
                    if ubehandlede > 0:
                        res.blokkert.append(
                            BlokkertPeriode(
                                kjede=kjede,
                                periode=p["periode"],
                                grunn=(
                                    f"Periode {p['periode']} har {ubehandlede} ubehandlede avvik "
                                    "og kan ikke slettes før de er behandlet"
                                ),
                            )
                        )
                        continue
                conn.execute(
                    text("SELECT set_config('datasheet.slett_periode_id', :pid, true)"),
                    {"pid": str(p["id"])},
                )
                if kjede == "kjoring":
                    antall_avvik = int(
                        conn.execute(
                            text(
                                "DELETE FROM avvik USING kjoring k "
                                "WHERE avvik.kjoring_id = k.id AND k.periode_id = :pid"
                            ),
                            {"pid": p["id"]},
                        ).rowcount
                    )
                slett_sql = (
                    "DELETE FROM kjoring WHERE periode_id = :pid"
                    if kjede == "kjoring"
                    else "DELETE FROM styringslogg WHERE periode_id = :pid"
                )
                slettede_rader = int(conn.execute(text(slett_sql), {"pid": p["id"]}).rowcount)
                conn.execute(
                    text("UPDATE logg_periode SET status = 'slettet', slettet = :na WHERE id = :pid"),
                    {"na": tidspunkt, "pid": p["id"]},
                )
                skriv_kontrollpunkt(
                    kjede=kjede,
                    periode=p["periode"],
                    nokkel_id=p["nokkel_id"],
                    status="slettet",
                    antall_rader=int(p["antall_rader"]),
                    siste_hash=p["siste_hash"],
                    tid=tidspunkt,
                )
                res.slettet.append(
                    SlettetPeriode(
                        kjede=kjede,
                        periode=p["periode"],
                        antall_rader=slettede_rader,
                        antall_avvik=antall_avvik,
                    )
                )
    return res
