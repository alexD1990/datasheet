"""Revisjonsloggen (`kjoring`): bare tillegg, med hash-kjede (B7, B9, B15).

**Hash-utvalget (versjon 3).** `hash` er HMAC-SHA256 (heksadesimal) med nøkkelen i
`DATASHEET_LOGG_HMAC_NOKKEL`, over kanonisk JSON (sorterte nøkler, ingen mellomrom, UTF-8) av dette
objektet:

| Nøkkel | Verdi |
| --- | --- |
| `v` | `3` (versjonen av utvalget, også lagret i `kjoring.hash_versjon`) |
| `kjoring_id` | UUID som tekst |
| `tid` | UTC, ISO 8601 med mikrosekunder, f.eks. `2026-12-10T09:15:02.123456+00:00` |
| `bruker_id`, `bruker` | stabil ID og visningsnavn |
| `versjon_id` | heltall |
| `parametre` | objektet som er lagret (bare tekst, lister av tekst og null) |
| `formaal` | tekst eller null |
| `antall_rader`, `varighet_ms` | heltall eller null |
| `status` | `ok`, `feil`, `avvist` eller `tidsavbrudd` |
| `sql_hash` | SHA-256 av `sporring_versjon.sql` (den publiserte teksten), uansett status |
| `grunn` | grunnen til at forsøket ble avvist, eller null |
| `test` | `true` for testkjøringer av utkast fra admin-web, ellers `false` (fra versjon 3) |
| `forrige_hash` | `hash` på raden før, eller 64 nuller for den første |

`id` er ikke med; rekkefølgen er gitt av `forrige_hash`.

Versjon 2 er det samme utvalget uten `test` (fase 1 og 2). Rader med versjon 2 verifiseres fortsatt,
men må ha `test = false`; ellers er raden endret.

**Nøkkelen** kommer fra kundens hemmelighetslager gjennom miljøet, aldri fra metadatabasen. Den som
eier databasen, men ikke har nøkkelen, kan derfor ikke skrive om kjeden eller legge til rader uten
at verifiseringen oppdager det. Mangler nøkkelen, starter ikke API-et. Bytte av nøkkel krever en ny
hash-versjon eller en ny periode (B14) og er ikke laget ennå.

Versjon 1 (ren SHA-256 uten nøkkel) ble brukt i utviklingen av fase 1 og godtas ikke: den som eier
databasen, kan beregne den selv. Verifiseringen avviser rader med en versjon den ikke kjenner.

**Skriving etter tur.** Hver ny rad skrives i en transaksjon som først tar en advisory lock
(`pg_advisory_xact_lock`), leser siste `hash` og setter `tid` selv. Flere API-kopier kan derfor
skrive samtidig uten å forgrene kjeden (`UNIQUE (forrige_hash)` stopper det uansett).

**Verifisering** går gjennom alle rader i rekkefølge og finner endrede rader (hashen stemmer ikke)
og slettede eller innsatte rader (`forrige_hash` stemmer ikke med raden før). Slettede rader *på
slutten* kan ikke oppdages av kjeden alene; derfor returneres antall og siste hash, så de kan
sammenlignes med kontrollpunkter lagret utenfor metadatabasen (B15).

Resultatdata lagres aldri.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import Engine, text

from .loggperiode import sikre_apen_periode
from .nokkelring import Nokkelring, som_nokkelring

HASH_VERSJON = 3
KJENTE_VERSJONER = frozenset({2, 3})
NULLHASH = "0" * 64
# Nøkkelen til advisory lock for skriving til kjeden: «datashee» som tall.
LAAS_NOKKEL = 0x6461746173686565
MAKS_FEIL = 100


def sha256(tekst: str) -> str:
    return hashlib.sha256(tekst.encode("utf-8")).hexdigest()


def rens(tekst: str) -> str:
    """Postgres kan ikke lagre NUL i tekst eller JSONB; den byttes med U+FFFD før hashing og lagring."""
    return tekst.replace("\x00", "\ufffd")


def til_loggverdi(verdi: Any) -> Any:
    """Gjør en parameterverdi om til det som lagres i `parametre`: tekst, lister av tekst eller null.
    Tall lagres som tekst, så JSONB ikke kan endre formatet og ødelegge hashen."""
    if verdi is None:
        return None
    if isinstance(verdi, list | tuple):
        return [til_loggverdi(v) for v in verdi]
    if isinstance(verdi, bool):
        return "true" if verdi else "false"
    if isinstance(verdi, datetime | date):
        return verdi.isoformat()
    if isinstance(verdi, int | float | Decimal | str | uuid.UUID):
        return rens(str(verdi))
    raise TypeError(f"kan ikke logge verdi av typen {type(verdi).__name__}")


def _tid_tekst(tid: datetime) -> str:
    return tid.astimezone(UTC).isoformat(timespec="microseconds")


def hmac_hex(nokkel: bytes, objekt: Mapping[str, Any]) -> str:
    """HMAC-SHA256 (heksadesimal) av kanonisk JSON: sorterte nøkler, ingen mellomrom, UTF-8."""
    if not nokkel:
        raise ValueError("nøkkelen til hash-kjeden mangler")
    kanonisk = json.dumps(objekt, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hmac.new(nokkel, kanonisk.encode("utf-8"), hashlib.sha256).hexdigest()


def beregn_hash(rad: Mapping[str, Any], nokkel: bytes) -> str:
    """HMAC-SHA256 av hash-utvalget i radens versjon (2 eller 3). `nokkel` er
    `DATASHEET_LOGG_HMAC_NOKKEL`."""
    versjon = rad.get("hash_versjon", HASH_VERSJON)
    if versjon not in KJENTE_VERSJONER:
        raise ValueError(f"ukjent hash-versjon {versjon}")
    objekt: dict[str, Any] = {
        "v": versjon,
        "kjoring_id": str(rad["kjoring_id"]),
        "tid": _tid_tekst(rad["tid"]),
        "bruker_id": rad["bruker_id"],
        "bruker": rad["bruker"],
        "versjon_id": rad["versjon_id"],
        "parametre": rad["parametre"],
        "formaal": rad["formaal"],
        "antall_rader": rad["antall_rader"],
        "varighet_ms": rad["varighet_ms"],
        "status": rad["status"],
        "sql_hash": rad["sql_hash"],
        "grunn": rad["grunn"],
        "forrige_hash": rad["forrige_hash"],
    }
    if versjon >= 3:
        objekt["test"] = bool(rad["test"])
    return hmac_hex(nokkel, objekt)


@dataclass(frozen=True)
class NyKjoring:
    kjoring_id: uuid.UUID
    bruker_id: str
    bruker: str
    versjon_id: int
    parametre: dict[str, Any]
    formaal: str | None
    antall_rader: int | None
    varighet_ms: int | None
    status: str
    sql_hash: str
    grunn: str | None = None
    test: bool = False


@dataclass(frozen=True)
class LagretKjoring:
    id: int
    kjoring_id: uuid.UUID
    tid: datetime
    hash: str


def skriv(
    engine: Engine,
    ny: NyKjoring,
    nokkel: bytes | Nokkelring,
    *,
    tid: datetime | None = None,
) -> LagretKjoring:
    """Legger en kjøring til i kjeden, etter tur, innenfor riktig loggperiode (B26, B27)."""
    ring = som_nokkelring(nokkel)
    parametre = {rens(k): til_loggverdi(v) for k, v in ny.parametre.items()}
    tidspunkt = tid or datetime.now(UTC)
    with engine.begin() as conn:
        conn.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": LAAS_NOKKEL})
        forrige = conn.execute(text("SELECT hash FROM kjoring ORDER BY id DESC LIMIT 1")).scalar_one_or_none()
        if forrige is None:
            forrige = conn.execute(
                text(
                    "SELECT siste_hash FROM logg_periode "
                    "WHERE kjede = 'kjoring' AND siste_hash IS NOT NULL ORDER BY id DESC LIMIT 1"
                )
            ).scalar_one_or_none()
        forrige_hash = forrige or NULLHASH
        periode_id = sikre_apen_periode(conn, "kjoring", ring, forrige_hash, tidspunkt)
        rad: dict[str, Any] = {
            "kjoring_id": ny.kjoring_id,
            "tid": tidspunkt,
            "bruker_id": rens(ny.bruker_id),
            "bruker": rens(ny.bruker),
            "versjon_id": ny.versjon_id,
            "parametre": parametre,
            "formaal": None if ny.formaal is None else rens(ny.formaal),
            "antall_rader": ny.antall_rader,
            "varighet_ms": ny.varighet_ms,
            "status": ny.status,
            "sql_hash": ny.sql_hash,
            "forrige_hash": forrige_hash,
            "grunn": None if ny.grunn is None else rens(ny.grunn)[:1000],
            "test": ny.test,
            "hash_versjon": HASH_VERSJON,
            "periode_id": periode_id,
        }
        rad["hash"] = beregn_hash(rad, ring.aktiv_nokkel)
        id_ = conn.execute(
            text(
                "INSERT INTO kjoring (kjoring_id, tid, bruker_id, bruker, versjon_id, parametre, formaal, "
                "antall_rader, varighet_ms, status, sql_hash, forrige_hash, grunn, test, hash_versjon, "
                "periode_id, hash) VALUES "
                "(:kjoring_id, :tid, :bruker_id, :bruker, :versjon_id, CAST(:parametre AS jsonb), :formaal, "
                ":antall_rader, :varighet_ms, :status, :sql_hash, :forrige_hash, :grunn, :test, :hash_versjon, "
                ":periode_id, :hash) RETURNING id"
            ),
            {**rad, "parametre": json.dumps(parametre, ensure_ascii=False)},
        ).scalar_one()
    return LagretKjoring(id=id_, kjoring_id=ny.kjoring_id, tid=rad["tid"], hash=rad["hash"])


@dataclass
class PeriodeStatus:
    periode: str
    nokkel_id: str
    status: str
    antall_rader: int
    siste_hash: str
    ok: bool


@dataclass
class Verifisering:
    ok: bool
    antall: int
    siste_hash: str
    feil: list[dict[str, Any]] = field(default_factory=list)
    feil_totalt: int = 0
    perioder: list[PeriodeStatus] = field(default_factory=list)


def verifiser(engine: Engine, nokkel: bytes | Nokkelring) -> Verifisering:
    """Går gjennom hele kjeden i id-rekkefølge på tvers av perioder og rapporterer de første
    `MAKS_FEIL` feilene.

    Hver periode verifiseres med nøkkelen for sin `nokkel_id` (B27). Mangler nøkkelen, meldes feil.
    Slettede perioder hoppes over ved hjelp av det lagrede kontrollpunktet (`start_hash` -> `siste_hash`).
    """
    ring = som_nokkelring(nokkel)
    forrige = NULLHASH
    antall = 0
    feil: list[dict[str, Any]] = []
    feil_totalt = 0

    def meld(rad_id: int | None, kjoring_id: str | None, grunn: str) -> None:
        nonlocal feil_totalt
        feil_totalt += 1
        if len(feil) < MAKS_FEIL:
            entry: dict[str, Any] = {"id": rad_id, "feil": grunn}
            if kjoring_id is not None:
                entry["kjoring_id"] = kjoring_id
            feil.append(entry)

    _SELECT_ALLE = (
        "SELECT id, kjoring_id, tid, bruker_id, bruker, versjon_id, parametre, formaal, "
        "antall_rader, varighet_ms, status, sql_hash, forrige_hash, grunn, test, hash_versjon, "
        "periode_id, hash FROM kjoring ORDER BY id"
    )

    with engine.connect() as conn:
        perioder = (
            conn.execute(
                text(
                    "SELECT id, periode, nokkel_id, status, antall_rader, start_hash, siste_hash "
                    "FROM logg_periode WHERE kjede = 'kjoring' ORDER BY id"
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

        # Hopp over innledende slettede perioder via lagret kontrollpunkt.
        for p in perioder:
            if p["status"] != "slettet":
                break
            pid = int(p["id"])
            if p["start_hash"] != forrige:
                p_ok[pid] = False
                meld(
                    None, None, f"brudd i kjeden ved start av periode {p['periode']}: start_hash stemmer ikke"
                )
            forrige = p["siste_hash"]

        rader = conn.execution_options(yield_per=1000).execute(text(_SELECT_ALLE))
        for rad in rader.mappings():
            antall += 1
            pid_ra = rad["periode_id"]
            pid = int(pid_ra) if pid_ra is not None else None
            p_rad = periode_kart.get(pid) if pid is not None else None

            if p_rad is not None and p_rad["status"] == "slettet":
                p_ok[pid] = False  # type: ignore[index]
                meld(rad["id"], str(rad["kjoring_id"]), f"rad tilhører slettet periode {p_rad['periode']}")

            nokkel_bytes: bytes | None
            if p_rad is not None:
                nokkel_bytes = ring.hent(p_rad["nokkel_id"])
            else:
                nokkel_bytes = ring.aktiv_nokkel

            if rad["forrige_hash"] != forrige:
                if pid is not None:
                    p_ok[pid] = False
                meld(
                    rad["id"],
                    str(rad["kjoring_id"]),
                    "brudd i kjeden: forrige_hash stemmer ikke med raden før (rad slettet eller satt inn)",
                )
            if nokkel_bytes is None:
                if pid is not None:
                    p_ok[pid] = False
                    if pid not in manglende_meldt:
                        manglende_meldt.add(pid)
                        meld(
                            None,
                            None,
                            f"mangler nøkkel for nøkkel-ID {p_rad['nokkel_id']!r} i periode {p_rad['periode']}",  # type: ignore[index]
                        )
            elif rad["hash_versjon"] not in KJENTE_VERSJONER:
                if pid is not None:
                    p_ok[pid] = False
                meld(
                    rad["id"],
                    str(rad["kjoring_id"]),
                    f"ukjent hash-versjon {rad['hash_versjon']}: raden kan ikke verifiseres",
                )
            elif rad["hash_versjon"] < 3 and rad["test"]:
                if pid is not None:
                    p_ok[pid] = False
                meld(
                    rad["id"],
                    str(rad["kjoring_id"]),
                    "innholdet er endret: testmerket kan ikke stå på en rad med hash-versjon 2",
                )
            elif not hmac.compare_digest(beregn_hash(rad, nokkel_bytes), rad["hash"]):
                if pid is not None:
                    p_ok[pid] = False
                meld(
                    rad["id"], str(rad["kjoring_id"]), "innholdet er endret: hashen stemmer ikke med feltene"
                )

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
                        None,
                        None,
                        f"kontrollpunktet for avsluttet periode {p['periode']} stemmer ikke med radene",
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
