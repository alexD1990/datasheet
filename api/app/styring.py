"""Styring (fase 3): revisjonsloggen, statistikk og avvik under `/api/v1/styring/`.

Alle søk, eksporter og verifiseringer skrives til styringsloggen (`styringslogg.py`) før svaret
gis. Rollen `styring` leser; rollen `dataansvarlig` behandler avvik og legger inn overvåkede nøkler.
"""

from __future__ import annotations

import csv
import io
import logging
import uuid
from datetime import UTC, date, datetime, time, timedelta
from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, Path, Query, Request, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import Connection, text

from . import logg, styringslogg
from .avvik import nokkel_hash
from .config import Innstillinger
from .nokkeltyper import NOKKELTYPER, UgyldigNokkel, normaliser
from .palogging import Bruker
from .roller import Dataansvarlig, Styring, StyringEllerDataansvarlig

log = logging.getLogger("datasheet.styring")

styring = APIRouter(prefix="/api/v1/styring", tags=["styring"])

MAKS_SIDE = 500
MAKS_EKSPORT = 100_000
# Celler som Excel kan tolke som formel (CSV-injeksjon). Nøytraliseres med en apostrof foran.
FORMELTEGN = ("=", "+", "-", "@", "\t", "\r")


def _skriv(
    request: Request, bruker: Bruker, handling: str, detaljer: dict[str, Any], antall: int | None
) -> None:
    i: Innstillinger = request.app.state.innstillinger
    styringslogg.skriv(request.app.state.metadata, bruker, handling, detaljer, antall, i.logg_nokkelring)


# --- søk i revisjonsloggen ---


Status = Literal["ok", "feil", "avvist", "tidsavbrudd"]


class Loggfilter(BaseModel):
    bruker: str | None = Field(default=None, max_length=200)
    sporring_id: int | None = None
    fra: date | None = None
    til: date | None = None
    status: Status | None = None
    nokkel: str | None = Field(default=None, max_length=100)
    test: bool | None = None
    # Én bestemt kjøring (lenken fra avvik). Lagres som tekst, så detaljene i styringsloggen er enkle JSON.
    kjoring_id: str | None = None

    def detaljer(self) -> dict[str, Any]:
        return self.model_dump(exclude_none=True)


def _filter(
    bruker: Annotated[str | None, Query(max_length=200, description="bruker-ID eller brukernavn")] = None,
    sporring_id: Annotated[int | None, Query()] = None,
    fra: Annotated[date | None, Query(description="fra og med dato")] = None,
    til: Annotated[date | None, Query(description="til og med dato")] = None,
    status: Annotated[Status | None, Query()] = None,
    nokkel: Annotated[str | None, Query(max_length=100, description="nøkkel eller parameterverdi")] = None,
    test: Annotated[
        bool | None, Query(description="bare testkjøringer (true) eller bare vanlige (false)")
    ] = None,
    kjoring_id: Annotated[uuid.UUID | None, Query(description="én bestemt kjøring")] = None,
) -> Loggfilter:
    return Loggfilter(
        bruker=bruker,
        sporring_id=sporring_id,
        fra=fra,
        til=til,
        status=status,
        nokkel=nokkel,
        test=test,
        kjoring_id=None if kjoring_id is None else str(kjoring_id),
    )


def _hvor(f: Loggfilter, sone: Any) -> tuple[str, dict[str, Any]]:
    deler = ["TRUE"]
    p: dict[str, Any] = {}
    if f.bruker:
        deler.append("(k.bruker_id = :bruker OR k.bruker = :bruker)")
        p["bruker"] = f.bruker.strip()
    if f.sporring_id is not None:
        deler.append("v.sporring_id = :sporring_id")
        p["sporring_id"] = f.sporring_id
    if f.kjoring_id:
        deler.append("k.kjoring_id = CAST(:kjoring_id AS uuid)")
        p["kjoring_id"] = f.kjoring_id
    if f.fra:
        deler.append("k.tid >= :fra")
        p["fra"] = datetime.combine(f.fra, time(), sone)
    if f.til:
        deler.append("k.tid < :til")
        p["til"] = datetime.combine(f.til + timedelta(days=1), time(), sone)
    if f.status:
        deler.append("k.status = :status")
        p["status"] = f.status
    if f.test is not None:
        deler.append("k.test = :test")
        p["test"] = f.test
    if f.nokkel:
        # Hvem har slått opp denne nøkkelen? Nøkler lagres normalisert, så prøv alle nøkkeltypene.
        kandidater = {f.nokkel.strip()}
        for t in NOKKELTYPER:
            try:
                kandidater.add(normaliser(t, f.nokkel))
            except UgyldigNokkel:
                pass
        deler.append(
            "(EXISTS (SELECT 1 FROM jsonb_array_elements_text(CASE WHEN jsonb_typeof(k.parametre->'nokler') = 'array' "
            "THEN k.parametre->'nokler' ELSE '[]'::jsonb END) n WHERE n = ANY(:nokler)) "
            "OR EXISTS (SELECT 1 FROM jsonb_each_text(k.parametre) e WHERE e.value = ANY(:nokler)))"
        )
        p["nokler"] = sorted(kandidater)
    return " AND ".join(deler), p


_LOGGKOLONNER = (
    "k.id, k.kjoring_id, k.tid, k.bruker_id, k.bruker, v.sporring_id, s.navn AS sporring, v.versjon, k.status, "
    "k.test, k.formaal, k.antall_rader, k.varighet_ms, k.grunn, k.parametre"
)
_LOGGFRA = (
    "FROM kjoring k JOIN sporring_versjon v ON v.id = k.versjon_id JOIN sporring s ON s.id = v.sporring_id"
)


class LoggradUt(BaseModel):
    id: int
    kjoring_id: uuid.UUID
    tid: datetime
    bruker_id: str
    bruker: str
    sporring_id: int
    sporring: str
    versjon: int
    status: str
    test: bool
    formaal: str | None
    antall_rader: int | None
    varighet_ms: int | None
    grunn: str | None
    parametre: dict[str, Any]


class LoggsideUt(BaseModel):
    rader: list[LoggradUt]
    totalt: int
    side: int
    per_side: int


@styring.get("/logg")
def sok_i_logg(
    request: Request,
    bruker: Styring,
    side: Annotated[int, Query(ge=1)] = 1,
    per_side: Annotated[int, Query(ge=1, le=MAKS_SIDE)] = 50,
    bruker_: Annotated[str | None, Query(alias="bruker", max_length=200)] = None,
    sporring_id: int | None = None,
    fra: date | None = None,
    til: date | None = None,
    status: Status | None = None,
    nokkel: Annotated[str | None, Query(max_length=100)] = None,
    test: bool | None = None,
    kjoring_id: uuid.UUID | None = None,
) -> LoggsideUt:
    """Søk i revisjonsloggen, nyeste først. Søket logges i styringsloggen."""
    f = _filter(bruker_, sporring_id, fra, til, status, nokkel, test, kjoring_id)
    i: Innstillinger = request.app.state.innstillinger
    hvor, p = _hvor(f, i.sone)
    with request.app.state.metadata.connect() as conn:
        totalt = conn.execute(text(f"SELECT count(*) {_LOGGFRA} WHERE {hvor}"), p).scalar_one()  # noqa: S608
        rader = (
            conn.execute(
                text(
                    f"SELECT {_LOGGKOLONNER} {_LOGGFRA} WHERE {hvor} ORDER BY k.id DESC LIMIT :lim OFFSET :off"
                ),  # noqa: S608
                {**p, "lim": per_side, "off": (side - 1) * per_side},
            )
            .mappings()
            .all()
        )
    _skriv(request, bruker, "logg_sok", {**f.detaljer(), "side": side}, len(rader))
    return LoggsideUt(rader=[LoggradUt(**r) for r in rader], totalt=totalt, side=side, per_side=per_side)


def noytraliser(verdi: Any) -> str:
    """Tekst til en CSV-celle som Excel ikke kan tolke som formel."""
    tekst = "" if verdi is None else str(verdi)
    return "'" + tekst if tekst.startswith(FORMELTEGN) else tekst


@styring.get("/logg.csv")
def eksporter_logg(
    request: Request,
    bruker: Styring,
    bruker_: Annotated[str | None, Query(alias="bruker", max_length=200)] = None,
    sporring_id: int | None = None,
    fra: date | None = None,
    til: date | None = None,
    status: Status | None = None,
    nokkel: Annotated[str | None, Query(max_length=100)] = None,
    test: bool | None = None,
    kjoring_id: uuid.UUID | None = None,
) -> Response:
    """CSV for Excel (semikolon, UTF-8 med BOM). Celler som kan tolkes som formel, nøytraliseres.
    Høyst 100 000 rader; eksporten logges i styringsloggen."""
    f = _filter(bruker_, sporring_id, fra, til, status, nokkel, test, kjoring_id)
    i: Innstillinger = request.app.state.innstillinger
    hvor, p = _hvor(f, i.sone)
    with request.app.state.metadata.connect() as conn:
        rader = (
            conn.execute(
                text(f"SELECT {_LOGGKOLONNER} {_LOGGFRA} WHERE {hvor} ORDER BY k.id LIMIT :lim"),  # noqa: S608
                {**p, "lim": MAKS_EKSPORT + 1},
            )
            .mappings()
            .all()
        )
    if len(rader) > MAKS_EKSPORT:
        raise HTTPException(
            400, f"Mer enn {MAKS_EKSPORT} rader; snevre inn søket (f.eks. en kortere periode)"
        )
    _skriv(request, bruker, "logg_eksport", f.detaljer(), len(rader))
    ut = io.StringIO()
    w = csv.writer(ut, delimiter=";", lineterminator="\r\n")
    kolonner = [
        "id",
        "kjoring_id",
        "tid",
        "bruker_id",
        "bruker",
        "sporring_id",
        "sporring",
        "versjon",
        "status",
        "test",
        "formaal",
        "antall_rader",
        "varighet_ms",
        "grunn",
        "parametre",
    ]
    w.writerow(kolonner)
    for r in rader:
        rad = dict(r)
        rad["tid"] = r["tid"].astimezone(i.sone).isoformat(timespec="seconds")
        rad["test"] = "ja" if r["test"] else "nei"
        rad["parametre"] = ", ".join(
            f"{k}={'|'.join(v) if isinstance(v, list) else v}" for k, v in sorted(r["parametre"].items())
        )
        w.writerow([noytraliser(rad[k]) for k in kolonner])
    navn = f"revisjonslogg-{datetime.now(UTC):%Y%m%d-%H%M%S}.csv"
    return Response(
        content="﻿" + ut.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{navn}"', "Cache-Control": "no-store"},
    )


# --- verifisering ---


class PeriodeUt(BaseModel):
    periode: str
    nokkel_id: str
    status: str
    antall_rader: int
    siste_hash: str
    ok: bool


class KjedeUt(BaseModel):
    ok: bool
    antall: int
    siste_hash: str
    feil_totalt: int
    feil: list[dict[str, Any]]
    perioder: list[PeriodeUt] = []


class VerifiseringUt(KjedeUt):
    """Revisjonsloggen (`kjoring`) på toppnivå, som i fase 1, og styringsloggen ved siden av."""

    styringslogg: KjedeUt


@styring.get("/logg/verifiser")
def verifiser_logg(request: Request, bruker: Styring) -> VerifiseringUt:
    """Sjekker at hash-kjedene i revisjonsloggen og styringsloggen er hele på tvers av perioder.
    Antall og siste hash kan sammenlignes med kontrollpunkter utenfor metadatabasen (B15, B26, B27).
    Verifiseringen logges."""
    i: Innstillinger = request.app.state.innstillinger
    engine = request.app.state.metadata
    ring = i.logg_nokkelring
    k = logg.verifiser(engine, ring)
    s = styringslogg.verifiser(engine, ring)
    log.info(
        "Logg verifisert av %s: ok=%s antall=%s styringslogg ok=%s", bruker.bruker_id, k.ok, k.antall, s.ok
    )
    _skriv(
        request,
        bruker,
        "logg_verifisering",
        {"ok": k.ok, "antall": k.antall, "siste_hash": k.siste_hash, "styringslogg_ok": s.ok},
        k.antall,
    )
    return VerifiseringUt(
        ok=k.ok,
        antall=k.antall,
        siste_hash=k.siste_hash,
        feil_totalt=k.feil_totalt,
        feil=k.feil,
        perioder=[PeriodeUt(**p.__dict__) for p in k.perioder],
        styringslogg=KjedeUt(
            ok=s.ok,
            antall=s.antall,
            siste_hash=s.siste_hash,
            feil_totalt=s.feil_totalt,
            feil=s.feil,
            perioder=[PeriodeUt(**p.__dict__) for p in s.perioder],
        ),
    )


# --- statistikk ---


class TellingUt(BaseModel):
    noekkel: str
    navn: str
    antall: int
    ok: int
    avvist: int
    feil: int


class StatistikkUt(BaseModel):
    fra: date
    til: date
    per_sporring: list[TellingUt]
    per_bruker: list[TellingUt]
    per_uke: list[TellingUt]


@styring.get("/statistikk")
def statistikk(
    request: Request,
    bruker: Styring,
    fra: date | None = None,
    til: date | None = None,
) -> StatistikkUt:
    """Antall kjøringer per spørring, bruker og uke (ISO-uke i kundens tidssone). Testkjøringer telles
    ikke. Standard: de siste tolv ukene."""
    i: Innstillinger = request.app.state.innstillinger
    til = til or datetime.now(i.sone).date()
    fra = fra or til - timedelta(weeks=12)
    if fra > til:
        raise HTTPException(400, "Fra-datoen må være før til-datoen")
    p = {
        "fra": datetime.combine(fra, time(), i.sone),
        "til": datetime.combine(til + timedelta(days=1), time(), i.sone),
        "sone": i.tidssone,
    }
    tell = (
        "count(*) AS antall, count(*) FILTER (WHERE k.status = 'ok') AS ok, "
        "count(*) FILTER (WHERE k.status = 'avvist') AS avvist, "
        "count(*) FILTER (WHERE k.status IN ('feil', 'tidsavbrudd')) AS feil"
    )
    hvor = f"{_LOGGFRA} WHERE NOT k.test AND k.tid >= :fra AND k.tid < :til"
    with request.app.state.metadata.connect() as conn:

        def grupper(noekkel: str, navn: str, sortering: str) -> list[TellingUt]:
            sql = f"SELECT {noekkel} AS noekkel, {navn} AS navn, {tell} {hvor} GROUP BY 1, 2 ORDER BY {sortering}"  # noqa: S608
            return [
                TellingUt(**{**r, "noekkel": str(r["noekkel"])})
                for r in conn.execute(text(sql), p).mappings()
            ]

        uke = "to_char(k.tid AT TIME ZONE :sone, 'IYYY-\"U\"IW')"
        ut = StatistikkUt(
            fra=fra,
            til=til,
            per_sporring=grupper("v.sporring_id", "s.navn", "antall DESC, navn"),
            per_bruker=_per_bruker(conn, tell, hvor, p),
            per_uke=grupper(uke, uke, "noekkel"),
        )
    _skriv(request, bruker, "statistikk", {"fra": fra, "til": til}, None)
    return ut


def _per_bruker(conn: Connection, tell: str, hvor: str, p: dict[str, Any]) -> list[TellingUt]:
    sql = f"SELECT k.bruker_id AS noekkel, max(k.bruker) AS navn, {tell} {hvor} GROUP BY k.bruker_id ORDER BY antall DESC, navn"  # noqa: S608
    return [TellingUt(**r) for r in conn.execute(text(sql), p).mappings()]


# --- avvik ---


class AvvikUt(BaseModel):
    id: int
    regel: str
    alvorlighet: str
    beskrivelse: str
    opprettet: datetime
    bruker_id: str | None
    bruker: str
    kjoring_id: uuid.UUID
    tid: datetime
    sporring_id: int
    sporring: str
    behandlet_av: str | None
    behandlet: datetime | None
    behandlet_kommentar: str | None


@styring.get("/avvik")
def avviksliste(
    request: Request,
    bruker: StyringEllerDataansvarlig,
    behandlet: Annotated[Literal["nei", "ja", "alle"], Query()] = "nei",
    grense: Annotated[int, Query(ge=1, le=1000)] = 200,
) -> list[AvvikUt]:
    """Avvikene, nyeste først. Standard: de som ikke er behandlet."""
    with request.app.state.metadata.connect() as conn:
        rader = (
            conn.execute(
                text(
                    "SELECT a.id, a.regel, a.alvorlighet, a.beskrivelse, a.opprettet, a.bruker_id, k.bruker, k.kjoring_id, "
                    "k.tid, v.sporring_id, s.navn AS sporring, a.behandlet_av, a.behandlet, a.behandlet_kommentar "
                    "FROM avvik a JOIN kjoring k ON k.id = a.kjoring_id JOIN sporring_versjon v ON v.id = k.versjon_id "
                    "JOIN sporring s ON s.id = v.sporring_id "
                    "WHERE CAST(:b AS text) = 'alle' OR (CAST(:b AS text) = 'ja') = (a.behandlet IS NOT NULL) "
                    "ORDER BY a.id DESC LIMIT :g"
                ),
                {"g": grense, "b": behandlet},
            )
            .mappings()
            .all()
        )
    _skriv(request, bruker, "avvik_sok", {"behandlet": behandlet}, len(rader))
    return [AvvikUt(**r) for r in rader]


class BehandleInn(BaseModel):
    kommentar: str | None = Field(default=None, max_length=2000)


@styring.post("/avvik/{avvik_id}/behandlet")
def behandle_avvik(
    request: Request, avvik_id: Annotated[int, Path(ge=1)], inn: BehandleInn, bruker: Dataansvarlig
) -> dict[str, Any]:
    """Markerer et avvik som behandlet. Det kan bare gjøres én gang (databasen håndhever det)."""
    with request.app.state.metadata.begin() as conn:
        rad = conn.execute(
            text("SELECT behandlet FROM avvik WHERE id = :i FOR UPDATE"), {"i": avvik_id}
        ).first()
        if rad is None:
            raise HTTPException(404, "Fant ikke avviket")
        if rad.behandlet is not None:
            raise HTTPException(409, "Avviket er allerede behandlet")
        conn.execute(
            text(
                "UPDATE avvik SET behandlet_av = :b, behandlet = now(), behandlet_kommentar = :k WHERE id = :i"
            ),
            {"i": avvik_id, "b": bruker.bruker_id, "k": (inn.kommentar or "").strip() or None},
        )
    _skriv(request, bruker, "avvik_behandlet", {"avvik_id": avvik_id}, None)
    return {"id": avvik_id, "behandlet_av": bruker.bruker_id}


# --- overvåkede nøkler ---


class OvervaketInn(BaseModel):
    liste: str = Field(min_length=1, max_length=100)
    nokkeltype: str
    nokler: list[str | int] = Field(min_length=1, max_length=50_000)

    @field_validator("nokkeltype")
    @classmethod
    def _type(cls, v: str) -> str:
        if v not in NOKKELTYPER:
            raise ValueError(f"nøkkeltypen må være {', '.join(NOKKELTYPER)}")
        return v


class ListeUt(BaseModel):
    liste: str
    nokkeltype: str
    antall: int
    opprettet: datetime


@styring.get("/overvakede-nokler")
def overvakede_lister(request: Request, _: Dataansvarlig) -> list[ListeUt]:
    """Listene med overvåkede nøkler og hvor mange nøkler de har. Nøklene selv lagres bare som HMAC."""
    with request.app.state.metadata.connect() as conn:
        return [
            ListeUt(**r)
            for r in conn.execute(
                text(
                    "SELECT liste, nokkeltype, count(*) AS antall, min(opprettet) AS opprettet "
                    "FROM overvaket_nokkel GROUP BY liste, nokkeltype ORDER BY liste"
                )
            ).mappings()
        ]


@styring.post("/overvakede-nokler")
def legg_til_overvakede(request: Request, inn: OvervaketInn, bruker: Dataansvarlig) -> dict[str, Any]:
    """Legger nøkler til en liste (f.eks. «Ansatte»). Oppslag på dem gir avviket `overvaket_nokkel`."""
    i: Innstillinger = request.app.state.innstillinger
    gyldige: set[str] = set()
    ugyldige: list[dict[str, str]] = []
    for v in inn.nokler:
        try:
            gyldige.add(normaliser(inn.nokkeltype, v))
        except UgyldigNokkel as e:
            ugyldige.append({"verdi": str(v)[:20], "grunn": str(e)})
    liste = inn.liste.strip()
    with request.app.state.metadata.begin() as conn:
        lagt_til = 0
        for g in sorted(gyldige):
            lagt_til += conn.execute(
                text(
                    "INSERT INTO overvaket_nokkel (nokkeltype, nokkel_hash, liste, opprettet_av, nokkel_id) "
                    "VALUES (:t, :h, :l, :b, :nid) ON CONFLICT (nokkeltype, nokkel_hash) DO NOTHING"
                ),
                {
                    "t": inn.nokkeltype,
                    "h": nokkel_hash(i.logg_nokkel, inn.nokkeltype, g),
                    "l": liste,
                    "b": bruker.bruker_id,
                    "nid": i.logg_nokkel_id,
                },
            ).rowcount
    _skriv(request, bruker, "overvaket_endret", {"liste": liste, "handling": "lagt_til"}, lagt_til)
    return {"lagt_til": lagt_til, "fantes_fra_for": len(gyldige) - lagt_til, "ugyldige": ugyldige}


@styring.delete("/overvakede-nokler/{liste}")
def slett_overvaket_liste(request: Request, liste: str, bruker: Dataansvarlig) -> dict[str, int]:
    with request.app.state.metadata.begin() as conn:
        slettet = conn.execute(text("DELETE FROM overvaket_nokkel WHERE liste = :l"), {"l": liste}).rowcount
    if not slettet:
        raise HTTPException(404, "Fant ingen liste med det navnet")
    _skriv(request, bruker, "overvaket_endret", {"liste": liste, "handling": "slettet"}, slettet)
    return {"slettet": slettet}


# --- styringsloggen selv ---


class StyringsradUt(BaseModel):
    id: int
    tid: datetime
    bruker_id: str
    bruker: str
    handling: str
    detaljer: dict[str, Any]
    antall_rader: int | None


@styring.get("/styringslogg")
def les_styringslogg(
    request: Request,
    bruker: Styring,
    grense: Annotated[int, Query(ge=1, le=1000)] = 200,
) -> list[StyringsradUt]:
    """Hvem som har søkt i, eksportert og verifisert loggen, nyeste først. Også dette logges."""
    with request.app.state.metadata.connect() as conn:
        rader = (
            conn.execute(
                text(
                    "SELECT id, tid, bruker_id, bruker, handling, detaljer, antall_rader FROM styringslogg "
                    "ORDER BY id DESC LIMIT :g"
                ),
                {"g": grense},
            )
            .mappings()
            .all()
        )
    _skriv(request, bruker, "styringslogg_sok", {"grense": grense}, len(rader))
    return [StyringsradUt(**r) for r in rader]
