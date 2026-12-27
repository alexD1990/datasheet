"""Admin (fase 3): utkast, testkjøring, godkjenningsflyt og tilganger under `/api/v1/admin/`.

Rollene sjekkes per endepunkt (`roller.py`). Reglene håndheves i to lag, som i fase 1: her med
norske feilmeldinger, og i databasen (B9: låste versjoner, lovlige overganger, ingen egen
godkjenning). Avviser databasen likevel, oversettes feilen til norsk og 409.
"""

from __future__ import annotations

import logging
import re
from collections import Counter
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Path, Query, Request
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import Connection, text
from sqlalchemy.exc import DBAPIError, IntegrityError

from . import katalog, logg, skjema_utforsker, styringslogg
from .config import Innstillinger
from .katalog import KatalogFeil, ParameterDef
from .kjoring import Kjoremotor, Koblingslager
from .koblinger import KoblingsFeil, Tidsavbrudd
from .nokkeltyper import NOKKELTYPER
from .palogging import Bruker
from .roller import AdminLeser, Analytiker, Dataansvarlig
from .skjema_utforsker import UgyldigSql

log = logging.getLogger("datasheet.admin")

admin = APIRouter(prefix="/api/v1/admin", tags=["admin"])

_KONTROLLTEGN = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
MAKS_SQL = 100_000
MAKS_RADER_TILGANG = 100_000


def _tekst(v: str, felt: str, maks: int) -> str:
    v = v.strip()
    if len(v) > maks:
        raise ValueError(f"{felt} kan ha høyst {maks} tegn")
    if _KONTROLLTEGN.search(v):
        raise ValueError(f"{felt} kan ikke ha kontrolltegn")
    return v


# --- modeller ---


class ParameterInn(BaseModel):
    navn: str = Field(min_length=1, max_length=63)
    type: str
    pakrevd: bool = True
    er_liste: bool = False
    beskrivelse: str = Field(default="", max_length=500)

    def til_def(self) -> ParameterDef:
        return ParameterDef(self.navn, self.type, self.pakrevd, self.er_liste, self.beskrivelse.strip())


class VersjonInn(BaseModel):
    sql: str = Field(min_length=1, max_length=MAKS_SQL)
    kobling_id: int
    dataklasse: str = Field(min_length=1, max_length=100)
    inn_nokkeltype: str | None = None
    parametere: list[ParameterInn] = Field(default_factory=list, max_length=50)

    @field_validator("inn_nokkeltype")
    @classmethod
    def _nokkeltype(cls, v: str | None) -> str | None:
        if v is not None and v not in NOKKELTYPER:
            raise ValueError(f"nøkkeltypen må være {', '.join(NOKKELTYPER)} eller tom")
        return v


class SporringInn(VersjonInn):
    navn: str = Field(min_length=1, max_length=200)
    beskrivelse: str = Field(default="", max_length=2000)
    domene: str | None = Field(default=None, max_length=100)

    @field_validator("navn", "beskrivelse")
    @classmethod
    def _rens(cls, v: str) -> str:
        return _tekst(v, "teksten", 2000)


class SporringEndreInn(BaseModel):
    beskrivelse: str = Field(default="", max_length=2000)
    domene: str | None = Field(default=None, max_length=100)


class ForeslattGruppe(BaseModel):
    ad_gruppe: str = Field(min_length=1, max_length=200)
    visningsnavn: str = Field(default="", max_length=200)

    @field_validator("ad_gruppe", "visningsnavn")
    @classmethod
    def _rens(cls, v: str) -> str:
        return _tekst(v, "gruppen", 200)


class SendInn(BaseModel):
    kommentar: str | None = Field(default=None, max_length=2000)
    foreslatte_grupper: list[ForeslattGruppe] = Field(default_factory=list, max_length=20)


class BegrunnelseInn(BaseModel):
    begrunnelse: str = Field(min_length=1, max_length=2000)

    @field_validator("begrunnelse")
    @classmethod
    def _rens(cls, v: str) -> str:
        v = _tekst(v, "begrunnelsen", 2000)
        if not v:
            raise ValueError("begrunnelsen må fylles ut")
        return v


class KommentarInn(BaseModel):
    kommentar: str | None = Field(default=None, max_length=2000)


class TilgangInn(BaseModel):
    ad_gruppe: str = Field(min_length=1, max_length=200)
    visningsnavn: str = Field(default="", max_length=200)
    krever_formaal: bool = True
    maks_rader: int = Field(default=1000, ge=1, le=MAKS_RADER_TILGANG)

    @field_validator("ad_gruppe", "visningsnavn")
    @classmethod
    def _rens(cls, v: str) -> str:
        return _tekst(v, "gruppen", 200)


class TestInn(BaseModel):
    parametre: dict[str, Any] = Field(default_factory=dict)
    nokler: list[str | int | float | None] | None = None
    formaal: str | None = None


class KoblingUt(BaseModel):
    id: int
    navn: str
    dialekt: str


class TilgangUt(BaseModel):
    ad_gruppe: str
    visningsnavn: str
    krever_formaal: bool
    maks_rader: int


class HendelseUt(BaseModel):
    versjon_id: int
    hendelse: str
    bruker_id: str
    bruker: str
    begrunnelse: str | None
    foreslatte_grupper: list[dict[str, str]]
    tid: datetime


class ParameterUt(BaseModel):
    navn: str
    type: str
    pakrevd: bool
    er_liste: bool
    beskrivelse: str


class VersjonUt(BaseModel):
    id: int
    versjon: int
    status: str
    sql: str
    kobling_id: int
    kobling: str
    inn_nokkeltype: str | None
    dataklasse: str
    opprettet_av: str
    opprettet: datetime
    godkjent_av: str | None
    godkjent: datetime | None
    parametere: list[ParameterUt]


class SporringOversikt(BaseModel):
    id: int
    navn: str
    beskrivelse: str
    domene: str | None
    eier: str
    publisert_versjon: int | None
    til_godkjenning: int | None
    utkast: int | None
    antall_tilganger: int


class SporringUt(BaseModel):
    id: int
    navn: str
    beskrivelse: str
    domene: str | None
    eier: str
    versjoner: list[VersjonUt]
    tilganger: list[TilgangUt]
    hendelser: list[HendelseUt]


class TestUt(BaseModel):
    kjoring_id: str
    kolonner: list[str]
    rader: list[list[Any]]
    avkortet: bool
    antall_rader: int
    ugyldige_nokler: list[dict[str, str]] | None
    advarsler: list[str]


class OpprettetUt(BaseModel):
    sporring_id: int
    versjon_id: int


# --- hjelpere ---


def _feil(e: Exception) -> HTTPException:
    """Oversetter feil fra katalogen og databasen til norske svar."""
    if isinstance(e, KatalogFeil):
        tekst = str(e)
        tekst = tekst[:1].upper() + tekst[1:]
        if "laget selv" in tekst or "bidratt til selv" in tekst:
            return HTTPException(403, tekst)
        tilstand = ("versjonen er", "versjon ", "allerede", "bare utkast", "beholdes", "finnes ikke")
        return HTTPException(409 if any(o in tekst.lower() for o in tilstand) else 400, tekst)
    melding = str(getattr(e, "orig", e))
    if "ikke_egen_godkjenning" in melding:
        return HTTPException(403, "Du kan ikke godkjenne en versjon du har laget selv (fireøyneprinsippet)")
    if "sporring_navn_key" in melding:
        return HTTPException(409, "Det finnes allerede en spørring med dette navnet")
    if "låst" in melding or "insufficient_privilege" in melding:
        return HTTPException(409, "Versjonen er låst og kan ikke endres; lag en ny versjon")
    if "en_publisert_per_sporring" in melding:
        return HTTPException(409, "Spørringen har allerede en publisert versjon; prøv igjen")
    log.error("Uventet databasefeil i admin: %s", e.__class__.__name__)
    return HTTPException(500, "Databasen avviste endringen")


def _versjon_eller_404(conn: Connection, versjon_id: int) -> katalog.Versjon:
    try:
        return katalog.hent_versjon(conn, versjon_id)
    except KatalogFeil:
        raise HTTPException(404, "Fant ingen versjon med denne ID-en") from None


def _sporring_finnes(conn: Connection, sporring_id: int) -> None:
    if conn.execute(text("SELECT 1 FROM sporring WHERE id = :s"), {"s": sporring_id}).first() is None:
        raise HTTPException(404, "Fant ingen spørring med denne ID-en")


def _utfor(request: Request, gjor: Any) -> Any:
    """Kjører `gjor(conn)` i én transaksjon og oversetter feil."""
    try:
        with request.app.state.metadata.begin() as conn:
            return gjor(conn)
    except HTTPException:
        raise
    except (KatalogFeil, IntegrityError, DBAPIError) as e:
        raise _feil(e) from None


def _hent_sporring(conn: Connection, sporring_id: int) -> SporringUt:
    s = conn.execute(
        text("SELECT id, navn, beskrivelse, domene, eier FROM sporring WHERE id = :s"), {"s": sporring_id}
    ).first()
    if s is None:
        raise HTTPException(404, "Fant ingen spørring med denne ID-en")
    versjoner = []
    for v in conn.execute(
        text(
            "SELECT v.id, v.versjon, v.status, v.sql, v.kobling_id, k.navn AS kobling, v.inn_nokkeltype, "
            "v.dataklasse, v.opprettet_av, v.opprettet, v.godkjent_av, v.godkjent "
            "FROM sporring_versjon v JOIN kobling k ON k.id = v.kobling_id WHERE v.sporring_id = :s "
            "ORDER BY v.versjon DESC"
        ),
        {"s": sporring_id},
    ).mappings():
        parametere = [ParameterUt(**p.__dict__) for p in katalog._parametere(conn, v["id"])]
        versjoner.append(VersjonUt(**v, parametere=parametere))
    tilganger = [
        TilgangUt(**t)
        for t in conn.execute(
            text(
                "SELECT ad_gruppe, visningsnavn, krever_formaal, maks_rader FROM tilgang WHERE sporring_id = :s "
                "ORDER BY visningsnavn, ad_gruppe"
            ),
            {"s": sporring_id},
        ).mappings()
    ]
    hendelser = [
        HendelseUt(**h)
        for h in conn.execute(
            text(
                "SELECT g.versjon_id, g.hendelse, g.bruker_id, g.bruker, g.begrunnelse, g.foreslatte_grupper, g.tid "
                "FROM godkjenning g JOIN sporring_versjon v ON v.id = g.versjon_id WHERE v.sporring_id = :s "
                "ORDER BY g.id DESC"
            ),
            {"s": sporring_id},
        ).mappings()
    ]
    return SporringUt(**s._mapping, versjoner=versjoner, tilganger=tilganger, hendelser=hendelser)


def _hendelse(conn: Connection, versjon_id: int, hendelse: str, bruker: Bruker, **ekstra: Any) -> None:
    katalog.registrer_hendelse(
        conn, versjon_id, hendelse, bruker_id=bruker.bruker_id, bruker=bruker.bruker, **ekstra
    )


VersjonId = Annotated[int, Path(ge=1)]
SporringId = Annotated[int, Path(ge=1)]


# --- lese ---


@admin.get("/koblinger")
def koblinger(request: Request, _: AdminLeser) -> list[KoblingUt]:
    """Koblingene en spørring kan bruke. Navnet på hemmeligheten vises ikke."""
    with request.app.state.metadata.connect() as conn:
        return [
            KoblingUt(**r)
            for r in conn.execute(text("SELECT id, navn, dialekt FROM kobling ORDER BY navn")).mappings()
        ]


@admin.get("/sporringer")
def sporringer(request: Request, _: AdminLeser) -> list[SporringOversikt]:
    """Alle spørringer med versjonsstatus. Analytikere og dataansvarlige ser hele katalogen."""
    with request.app.state.metadata.connect() as conn:
        rader = conn.execute(
            text(
                "SELECT s.id, s.navn, s.beskrivelse, s.domene, s.eier, "
                "max(v.versjon) FILTER (WHERE v.status = 'publisert') AS publisert_versjon, "
                "max(v.versjon) FILTER (WHERE v.status = 'til_godkjenning') AS til_godkjenning, "
                "max(v.versjon) FILTER (WHERE v.status = 'utkast') AS utkast, "
                "(SELECT count(*) FROM tilgang t WHERE t.sporring_id = s.id) AS antall_tilganger "
                "FROM sporring s LEFT JOIN sporring_versjon v ON v.sporring_id = s.id "
                "GROUP BY s.id ORDER BY s.navn"
            )
        ).mappings()
        return [SporringOversikt(**r) for r in rader]


@admin.get("/sporringer/{sporring_id}")
def sporring(request: Request, sporring_id: SporringId, _: AdminLeser) -> SporringUt:
    """Én spørring med alle versjoner, tilganger og hendelser i godkjenningsflyten."""
    with request.app.state.metadata.connect() as conn:
        return _hent_sporring(conn, sporring_id)


# --- utkast (analytiker) ---


@admin.post("/sporringer", status_code=201)
def opprett(request: Request, inn: SporringInn, bruker: Analytiker) -> OpprettetUt:
    """Ny spørring med første utkast. SQL, parametere og nøkkeltype kontrolleres som i fase 1."""

    def gjor(conn: Connection) -> OpprettetUt:
        s = katalog.opprett_sporring(conn, inn.navn, bruker.bruker_id, inn.beskrivelse, inn.domene)
        v = katalog.opprett_utkast(
            conn,
            sporring_id=s,
            sql=inn.sql,
            kobling_id=inn.kobling_id,
            dataklasse=inn.dataklasse.strip(),
            opprettet_av=bruker.bruker_id,
            parametere=[p.til_def() for p in inn.parametere],
            inn_nokkeltype=inn.inn_nokkeltype,
        )
        return OpprettetUt(sporring_id=s, versjon_id=v)

    return _utfor(request, gjor)


@admin.patch("/sporringer/{sporring_id}")
def endre_sporring(
    request: Request, sporring_id: SporringId, inn: SporringEndreInn, _: Analytiker
) -> SporringUt:
    """Beskrivelse og domene. Navnet endres ikke, fordi brukerne kjenner spørringen på det."""

    def gjor(conn: Connection) -> SporringUt:
        _sporring_finnes(conn, sporring_id)
        conn.execute(
            text("UPDATE sporring SET beskrivelse = :b, domene = :d WHERE id = :s"),
            {"s": sporring_id, "b": _tekst(inn.beskrivelse, "beskrivelsen", 2000), "d": inn.domene},
        )
        return _hent_sporring(conn, sporring_id)

    return _utfor(request, gjor)


@admin.put("/versjoner/{versjon_id}")
def endre_utkast(
    request: Request, versjon_id: VersjonId, inn: VersjonInn, bruker: Analytiker
) -> SporringUt:
    """Endrer et utkast. En versjon til godkjenning, publisert eller trukket er låst."""

    def gjor(conn: Connection) -> SporringUt:
        v = _versjon_eller_404(conn, versjon_id)
        katalog.endre_utkast(
            conn,
            versjon_id,
            sql=inn.sql,
            kobling_id=inn.kobling_id,
            dataklasse=inn.dataklasse.strip(),
            parametere=[p.til_def() for p in inn.parametere],
            inn_nokkeltype=inn.inn_nokkeltype,
            bruker_id=bruker.bruker_id,
        )
        return _hent_sporring(conn, v.sporring_id)

    return _utfor(request, gjor)


@admin.post("/versjoner/{versjon_id}/ny-versjon", status_code=201)
def ny_versjon(request: Request, versjon_id: VersjonId, bruker: Analytiker) -> OpprettetUt:
    """Nytt utkast som kopi av en eksisterende versjon."""

    def gjor(conn: Connection) -> OpprettetUt:
        v = _versjon_eller_404(conn, versjon_id)
        ny = katalog.ny_versjon_fra(conn, versjon_id, bruker.bruker_id)
        return OpprettetUt(sporring_id=v.sporring_id, versjon_id=ny)

    return _utfor(request, gjor)


@admin.delete("/versjoner/{versjon_id}", status_code=204)
def slett_utkast(request: Request, versjon_id: VersjonId, _: Analytiker) -> None:
    """Sletter et utkast som aldri er sendt til godkjenning. Har det hendelser, beholdes det."""

    def gjor(conn: Connection) -> None:
        v = _versjon_eller_404(conn, versjon_id)
        if v.status != "utkast":
            raise KatalogFeil("bare utkast kan slettes")
        if conn.execute(text("SELECT 1 FROM godkjenning WHERE versjon_id = :v"), {"v": versjon_id}).first():
            raise KatalogFeil(
                "utkastet har vært til godkjenning og beholdes for historikken; endre det i stedet"
            )
        if conn.execute(
            text("SELECT 1 FROM kjoring WHERE versjon_id = :v LIMIT 1"), {"v": versjon_id}
        ).first():
            raise KatalogFeil("utkastet er testkjørt og står i revisjonsloggen; det beholdes")
        conn.execute(text("DELETE FROM parameter WHERE versjon_id = :v"), {"v": versjon_id})
        conn.execute(text("DELETE FROM sporring_versjon WHERE id = :v"), {"v": versjon_id})

    _utfor(request, gjor)


@admin.post("/versjoner/{versjon_id}/test")
def testkjor(request: Request, versjon_id: VersjonId, inn: TestInn, bruker: AdminLeser) -> TestUt:
    """Testkjøring med lav radgrense. Alltid logget og merket som test. For berikelser: advarsel når
    en nøkkel gir flere rader (B19)."""
    motor: Kjoremotor = request.app.state.kjoremotor
    i: Innstillinger = request.app.state.innstillinger
    svar = motor.testkjor(bruker, versjon_id, parametre=inn.parametre, formaal=inn.formaal, nokler=inn.nokler)
    advarsler: list[str] = []
    if svar.avkortet:
        advarsler.append(f"Svaret er avkortet ved {i.test_maks_rader} rader (grensen for testkjøring).")
    if inn.nokler is not None:
        if "nokkel" not in svar.kolonner:
            advarsler.append("Svaret mangler kolonnen «nokkel»; tillegget kan ikke koble radene til nøklene.")
        else:
            k = svar.kolonner.index("nokkel")
            flere = {n: c for n, c in Counter(str(r[k]) for r in svar.rader).items() if c > 1}
            if flere:
                eksempel = ", ".join(f"{c} rader" for c in list(flere.values())[:3])
                advarsler.append(
                    f"{len(flere)} nøkler gir flere rader ({eksempel}). Tillegget fyller da ingen verdier for "
                    "nøkkelen (B19). Skriv SQL-en slik at hver nøkkel gir høyst én rad."
                )
    return TestUt(
        kjoring_id=str(svar.kjoring_id),
        kolonner=svar.kolonner,
        rader=jsonable_encoder(svar.rader),
        avkortet=svar.avkortet,
        antall_rader=svar.antall_rader,
        ugyldige_nokler=None
        if svar.ugyldige_nokler is None
        else [{"verdi": u.verdi, "grunn": u.grunn} for u in svar.ugyldige_nokler],
        advarsler=advarsler,
    )


# --- godkjenningsflyt ---


@admin.post("/versjoner/{versjon_id}/send")
def send(request: Request, versjon_id: VersjonId, inn: SendInn, bruker: Analytiker) -> SporringUt:
    """Sender et utkast til godkjenning, med grupper analytikeren foreslår skal få tilgang."""

    def gjor(conn: Connection) -> SporringUt:
        v = _versjon_eller_404(conn, versjon_id)
        katalog.send_til_godkjenning(conn, versjon_id, bruker_id=bruker.bruker_id)
        _hendelse(
            conn,
            versjon_id,
            "sendt",
            bruker,
            begrunnelse=(inn.kommentar or "").strip() or None,
            foreslatte_grupper=[g.model_dump() for g in inn.foreslatte_grupper],
        )
        return _hent_sporring(conn, v.sporring_id)

    return _utfor(request, gjor)


@admin.post("/versjoner/{versjon_id}/trekk-tilbake")
def trekk_tilbake(
    request: Request, versjon_id: VersjonId, inn: KommentarInn, bruker: Analytiker
) -> SporringUt:
    """Analytikeren trekker en versjon tilbake fra godkjenning; den blir et utkast igjen."""

    def gjor(conn: Connection) -> SporringUt:
        v = _versjon_eller_404(conn, versjon_id)
        katalog.avvis(conn, versjon_id)
        _hendelse(
            conn, versjon_id, "trukket_tilbake", bruker, begrunnelse=(inn.kommentar or "").strip() or None
        )
        return _hent_sporring(conn, v.sporring_id)

    return _utfor(request, gjor)


@admin.post("/versjoner/{versjon_id}/godkjenn")
def godkjenn(request: Request, versjon_id: VersjonId, inn: KommentarInn, bruker: Dataansvarlig) -> SporringUt:
    """Godkjenner og publiserer. Forrige publiserte versjon trekkes. Ingen kan godkjenne sin egen."""
    i: Innstillinger = request.app.state.innstillinger

    def gjor(conn: Connection) -> SporringUt:
        v = _versjon_eller_404(conn, versjon_id)
        katalog.publiser(conn, versjon_id, godkjent_av=bruker.bruker_id, tillatte_dataklasser=i.dataklasser)
        _hendelse(conn, versjon_id, "godkjent", bruker, begrunnelse=(inn.kommentar or "").strip() or None)
        return _hent_sporring(conn, v.sporring_id)

    return _utfor(request, gjor)


@admin.post("/versjoner/{versjon_id}/avvis")
def avvis(request: Request, versjon_id: VersjonId, inn: BegrunnelseInn, bruker: Dataansvarlig) -> SporringUt:
    """Avviser med begrunnelse; versjonen blir et utkast igjen."""

    def gjor(conn: Connection) -> SporringUt:
        v = _versjon_eller_404(conn, versjon_id)
        katalog.avvis(conn, versjon_id)
        _hendelse(conn, versjon_id, "avvist", bruker, begrunnelse=inn.begrunnelse)
        return _hent_sporring(conn, v.sporring_id)

    return _utfor(request, gjor)


@admin.post("/versjoner/{versjon_id}/trekk")
def trekk(request: Request, versjon_id: VersjonId, inn: BegrunnelseInn, bruker: Dataansvarlig) -> SporringUt:
    """Trekker en publisert versjon: ingen kan kjøre spørringen før en ny versjon er godkjent."""

    def gjor(conn: Connection) -> SporringUt:
        v = _versjon_eller_404(conn, versjon_id)
        katalog.trekk(conn, versjon_id)
        _hendelse(conn, versjon_id, "trukket", bruker, begrunnelse=inn.begrunnelse)
        return _hent_sporring(conn, v.sporring_id)

    return _utfor(request, gjor)


# --- tilganger (dataansvarlig) ---


def _tilgang_rad(conn: Connection, sporring_id: int, ad_gruppe: str) -> dict[str, Any] | None:
    rad = (
        conn.execute(
            text(
                "SELECT ad_gruppe, visningsnavn, krever_formaal, maks_rader FROM tilgang "
                "WHERE sporring_id = :s AND ad_gruppe = :g"
            ),
            {"s": sporring_id, "g": ad_gruppe},
        )
        .mappings()
        .one_or_none()
    )
    return None if rad is None else dict(rad)


@admin.put("/sporringer/{sporring_id}/tilganger")
def sett_tilgang(
    request: Request, sporring_id: SporringId, inn: TilgangInn, bruker: Dataansvarlig
) -> SporringUt:
    """Gir en gruppe tilgang, eller endrer formålskrav, radgrense og visningsnavn."""
    i: Innstillinger = request.app.state.innstillinger

    def gjor(conn: Connection) -> SporringUt:
        _sporring_finnes(conn, sporring_id)
        gammel = _tilgang_rad(conn, sporring_id, inn.ad_gruppe)
        katalog.gi_tilgang(
            conn,
            sporring_id,
            inn.ad_gruppe,
            krever_formaal=inn.krever_formaal,
            maks_rader=inn.maks_rader,
            visningsnavn=inn.visningsnavn,
        )
        ny = {
            "ad_gruppe": inn.ad_gruppe,
            "visningsnavn": inn.visningsnavn,
            "krever_formaal": inn.krever_formaal,
            "maks_rader": inn.maks_rader,
        }
        styringslogg.skriv_paa_tilkobling(
            conn,
            bruker,
            "tilgang_gitt" if gammel is None else "tilgang_endret",
            {"sporring_id": sporring_id, "ad_gruppe": inn.ad_gruppe, "gammel": gammel, "ny": ny},
            1,
            i.logg_nokkelring,
        )
        return _hent_sporring(conn, sporring_id)

    return _utfor(request, gjor)


@admin.delete("/sporringer/{sporring_id}/tilganger/{ad_gruppe}")
def fjern_tilgang(
    request: Request, sporring_id: SporringId, ad_gruppe: str, bruker: Dataansvarlig
) -> SporringUt:
    i: Innstillinger = request.app.state.innstillinger

    def gjor(conn: Connection) -> SporringUt:
        _sporring_finnes(conn, sporring_id)
        gammel = _tilgang_rad(conn, sporring_id, ad_gruppe)
        if gammel is None or not katalog.fjern_tilgang(conn, sporring_id, ad_gruppe):
            raise HTTPException(404, "Gruppen har ikke tilgang til denne spørringen")
        styringslogg.skriv_paa_tilkobling(
            conn,
            bruker,
            "tilgang_fjernet",
            {"sporring_id": sporring_id, "ad_gruppe": ad_gruppe, "gammel": gammel},
            1,
            i.logg_nokkelring,
        )
        return _hent_sporring(conn, sporring_id)

    return _utfor(request, gjor)


# --- databaseutforsker, syntetisk forhåndsvisning og ad-hoc SQL-test (D4) ---


class SqlTestInn(BaseModel):
    kobling_id: int
    sql: str = Field(min_length=1, max_length=MAKS_SQL)
    parametre: dict[str, Any] = Field(default_factory=dict)


def _kobling_rad(request: Request, kobling_id: int) -> dict[str, Any]:
    with request.app.state.metadata.connect() as conn:
        rad = (
            conn.execute(
                text("SELECT id, navn, dialekt, hemmelighet_ref FROM kobling WHERE id = :id"),
                {"id": kobling_id},
            )
            .mappings()
            .one_or_none()
        )
    if rad is None:
        raise HTTPException(404, f"Kobling {kobling_id} finnes ikke")
    return dict(rad)


@admin.get("/koblinger/{kobling_id}/skjema")
def hent_kobling_skjema(request: Request, kobling_id: int, _: AdminLeser) -> list[dict[str, Any]]:
    """Returnerer tilgjengelige hovedgrupper (skjemaer), tabeller og kolonner fra information_schema."""
    rad = _kobling_rad(request, kobling_id)
    if rad["dialekt"] != "postgres":
        raise HTTPException(
            400, f"Skjema-utforsker støtter foreløpig bare PostgreSQL (ikke {rad['dialekt']})"
        )
    lager: Koblingslager = request.app.state.koblinger
    try:
        kob = lager.hent_fra_ref(rad["dialekt"], rad["hemmelighet_ref"])
        skjemaer = skjema_utforsker.hent_skjemaer(kob.engine)
    except KoblingsFeil as e:
        raise HTTPException(502, str(e)) from None
    return [
        {
            "skjema": s.skjema,
            "beskrivelse": s.beskrivelse,
            "tabeller": [
                {
                    "navn": t.navn,
                    "type": t.type,
                    "kolonner": [
                        {"navn": k.navn, "datatype": k.datatype, "kan_vaere_null": k.kan_vaere_null}
                        for k in t.kolonner
                    ],
                }
                for t in s.tabeller
            ],
        }
        for s in skjemaer
    ]


@admin.get("/koblinger/{kobling_id}/forhandsvisning")
def hent_syntetisk_forhandsvisning(
    request: Request,
    kobling_id: int,
    _: AdminLeser,
    skjema: Annotated[str, Query(min_length=1, max_length=100)],
    tabell: Annotated[str, Query(min_length=1, max_length=100)],
) -> dict[str, Any]:
    """Returnerer syntetisk forhåndsvisning generert kun fra metadata — leser aldri ekte rader."""
    rad = _kobling_rad(request, kobling_id)
    if rad["dialekt"] != "postgres":
        raise HTTPException(400, f"Forhåndsvisning støtter foreløpig bare PostgreSQL (ikke {rad['dialekt']})")
    lager: Koblingslager = request.app.state.koblinger
    try:
        kob = lager.hent_fra_ref(rad["dialekt"], rad["hemmelighet_ref"])
        preview = skjema_utforsker.syntetisk_forhandsvisning(kob.engine, skjema, tabell)
    except KoblingsFeil as e:
        raise HTTPException(502, str(e)) from None
    if preview is None:
        raise HTTPException(404, f"Fant ikke {skjema}.{tabell}")
    return preview


@admin.post("/sql-test")
def testkjor_ad_hoc_sql(request: Request, inn: SqlTestInn, bruker: AdminLeser) -> Any:
    """Kjører en ad-hoc SELECT/WITH-spørring bare når det er eksplisitt slått på (eller i demo).
    Hvert kall, også avviste og feilede, skrives til styringsloggen."""
    i: Innstillinger = request.app.state.innstillinger
    if not i.sql_test_tillatt:
        raise HTTPException(403, "Ad-hoc SQL-test er ikke aktivert i dette miljøet")
    lager: Koblingslager = request.app.state.koblinger
    detaljer: dict[str, Any] = {
        "kobling_id": inn.kobling_id,
        "sql": inn.sql,
        "sql_hash": logg.sha256(inn.sql),
        "status": "feil",
    }
    antall: int | None = None
    try:
        rad = _kobling_rad(request, inn.kobling_id)
        detaljer["dialekt"] = rad["dialekt"]
        kob = lager.hent_fra_ref(rad["dialekt"], rad["hemmelighet_ref"])
        svar = skjema_utforsker.kjor_sql_test(
            kob,
            rad["dialekt"],
            inn.sql,
            inn.parametre,
            maks_rader=i.test_maks_rader,
            tidsavbrudd_s=i.tidsavbrudd_s,
        )
        antall = int(svar["antall_rader"])
        detaljer["status"] = "ok"
        return jsonable_encoder(svar)
    except UgyldigSql as e:
        detaljer["status"] = "avvist"
        raise HTTPException(400, str(e)) from None
    except Tidsavbrudd as e:
        detaljer["status"] = "tidsavbrudd"
        raise HTTPException(504, str(e)) from None
    except KoblingsFeil as e:
        detaljer["status"] = "feil"
        raise HTTPException(502, str(e)) from None
    except HTTPException:
        detaljer["status"] = "avvist"
        raise
    finally:
        styringslogg.skriv(
            request.app.state.metadata,
            bruker,
            "sql_test",
            detaljer,
            antall,
            i.logg_nokkelring,
        )
