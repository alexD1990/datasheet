"""Ruter for Datasheet API. Alle ruter ligger under `/api/v1/`.

Start med `uvicorn --factory app.main:lag_app`.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Any

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from . import adminweb, demoweb, katalog
from .admin import admin
from .avvik import Avviksregler
from .config import Innstillinger
from .demo_auth import DemoUtsteder, demo_ruter
from .kjoring import Avvist, Kjoremotor, Koblingslager, Svar
from .nokkeltyper import NOKKELTYPER
from .palogging import Bruker, Nokkelsett, Tokenkontroll, hent_bruker
from .roller import roller
from .styring import styring

log = logging.getLogger("datasheet")

v1 = APIRouter(prefix="/api/v1")


@v1.get("/helse")
def helse(request: Request) -> JSONResponse:
    """Svarer 200 når metadatabasen svarer, ellers 503."""
    engine: Engine = request.app.state.metadata
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except SQLAlchemyError as e:
        log.warning("Metadatabasen svarer ikke: %s", e.__class__.__name__)
        return JSONResponse({"status": "feil", "metadatabase": "svarer ikke"}, status_code=503)
    return JSONResponse({"status": "ok", "metadatabase": "ok"})


class MegUt(Bruker):
    roller: list[str]


@v1.get("/meg")
def meg(request: Request, bruker: Annotated[Bruker, Depends(hent_bruker)]) -> MegUt:
    """Hvem tokenet tilhører, hvilke grupper det gir og rollene i admin og styring."""
    return MegUt(**bruker.model_dump(), roller=roller(bruker, request.app.state.innstillinger))


# --- katalog og kjøring ---

InnloggetBruker = Annotated[Bruker, Depends(hent_bruker)]


class ParameterUt(BaseModel):
    navn: str
    type: str
    pakrevd: bool
    er_liste: bool
    beskrivelse: str


class KatalogUt(BaseModel):
    id: int
    navn: str
    beskrivelse: str
    domene: str | None
    versjon: int
    inn_nokkeltype: str | None
    dataklasse: str
    krever_formaal: bool
    maks_rader: int
    parametere: list[ParameterUt]
    kolonner: list[str] = Field(default_factory=list)


class KjorInn(BaseModel):
    parametre: dict[str, Any] = Field(default_factory=dict)
    formaal: str | None = None


class BerikInn(KjorInn):
    nokler: list[str | int | float | None]


class UgyldigNokkelUt(BaseModel):
    verdi: str
    grunn: str


class KjoringUt(BaseModel):
    kjoring_id: uuid.UUID
    kolonner: list[str]
    rader: list[list[Any]]
    avkortet: bool
    antall_rader: int
    ugyldige_nokler: list[UgyldigNokkelUt] | None = None
    # Tillegg i v1 (eldre klienter ignorerer feltet): `tekst`, `tall`, `dato`, `tidspunkt` eller `boolsk`.
    kolonnetyper: list[str] = Field(default_factory=list)


def _ut(svar: Svar) -> KjoringUt:
    return KjoringUt(
        kjoring_id=svar.kjoring_id,
        kolonner=svar.kolonner,
        rader=jsonable_encoder(svar.rader),
        avkortet=svar.avkortet,
        antall_rader=svar.antall_rader,
        kolonnetyper=svar.kolonnetyper,
        ugyldige_nokler=None
        if svar.ugyldige_nokler is None
        else [UgyldigNokkelUt(verdi=u.verdi, grunn=u.grunn) for u in svar.ugyldige_nokler],
    )


@v1.get("/katalog")
def hent_katalog(
    request: Request,
    bruker: InnloggetBruker,
    nokkeltype: Annotated[str | None, Query(description="fnr, orgnr eller kontonr")] = None,
) -> list[KatalogUt]:
    """Publiserte spørringer brukeren har tilgang til. Med `nokkeltype`: berikelser for en markert kolonne."""
    if nokkeltype is not None and nokkeltype not in NOKKELTYPER:
        raise HTTPException(400, f"Ukjent nøkkeltype; bruk {', '.join(NOKKELTYPER)}")
    i: Innstillinger = request.app.state.innstillinger
    with request.app.state.metadata.connect() as conn:
        oppforinger = katalog.hent_katalog(conn, bruker.grupper, i.dataklasser, nokkeltype)
    return [_katalog_ut(o) for o in oppforinger]


@v1.get("/katalog/{sporring_id}")
def hent_katalogoppforing(request: Request, sporring_id: int, bruker: InnloggetBruker) -> KatalogUt:
    """Én publisert spørring med parameterskjemaet, hvis brukeren har tilgang til den. Ellers 404,
    så ID-er ikke avslører hva som finnes."""
    i: Innstillinger = request.app.state.innstillinger
    with request.app.state.metadata.connect() as conn:
        oppforinger = katalog.hent_katalog(conn, bruker.grupper, i.dataklasser, sporring_id=sporring_id)
    if not oppforinger:
        raise HTTPException(404, "Fant ingen spørring med denne ID-en som du har tilgang til")
    return _katalog_ut(oppforinger[0])


def _katalog_ut(o: katalog.KatalogOppforing) -> KatalogUt:
    return KatalogUt(
        **{k: v for k, v in o.__dict__.items() if k not in ("parametere", "kolonner")},
        parametere=[ParameterUt(**p.__dict__) for p in o.parametere],
        kolonner=list(o.kolonner),
    )


@v1.post("/kjor/{sporring_id}")
def kjor(request: Request, sporring_id: int, inn: KjorInn, bruker: InnloggetBruker) -> KjoringUt:
    """Kjører en publisert spørring med parameterskjema."""
    motor: Kjoremotor = request.app.state.kjoremotor
    return _ut(motor.kjor(bruker, sporring_id, parametre=inn.parametre, formaal=inn.formaal))


@v1.post("/berik/{sporring_id}")
def berik(request: Request, sporring_id: int, inn: BerikInn, bruker: InnloggetBruker) -> KjoringUt:
    """Beriker en liste med nøkler. Ugyldige nøkler returneres med grunn og sendes ikke til databasen."""
    motor: Kjoremotor = request.app.state.kjoremotor
    return _ut(
        motor.kjor(bruker, sporring_id, parametre=inn.parametre, formaal=inn.formaal, nokler=inn.nokler)
    )


async def _avvist(request: Request, feil: Exception) -> JSONResponse:
    assert isinstance(feil, Avvist)  # noqa: S101
    innhold: dict[str, Any] = {"detail": feil.melding}
    if feil.kjoring_id is not None:
        innhold["kjoring_id"] = str(feil.kjoring_id)
    return JSONResponse(innhold, status_code=feil.status_kode)


def lag_app(innstillinger: Innstillinger | None = None) -> FastAPI:
    i = innstillinger or Innstillinger()  # type: ignore[call-arg]  # leses fra miljøet

    @asynccontextmanager
    async def levetid(app: FastAPI) -> AsyncIterator[None]:
        yield
        app.state.koblinger.lukk()
        app.state.metadata.dispose()

    # Swagger UI og ReDoc er slått av: de henter JavaScript fra eksterne CDN-er,
    # og ingenting skal hente eksterne ressurser ved kjøring.
    app = FastAPI(
        title="Datasheet API",
        version="0.0.0",
        docs_url=None,
        redoc_url=None,
        openapi_url="/api/v1/openapi.json",
        lifespan=levetid,
    )
    app.state.metadata = create_engine(
        i.metadata_url, pool_pre_ping=True, connect_args={"connect_timeout": 3}
    )
    if i.demo_modus:
        demo_utsteder = DemoUtsteder(utsteder=i.oidc_issuer, publikum=i.oidc_audience)
        app.state.demo_utsteder = demo_utsteder
        nokkelsett = Nokkelsett(statisk_jwks=demo_utsteder.jwks())
    else:
        nokkelsett = Nokkelsett(
            jwks_url=i.oidc_jwks_url, jwks_fil=i.oidc_jwks_fil, levetid_s=i.oidc_nokkel_levetid_s
        )
    app.state.tokenkontroll = Tokenkontroll(i, nokkelsett)
    app.state.innstillinger = i
    app.state.koblinger = Koblingslager()
    app.state.kjoremotor = Kjoremotor(i, app.state.metadata, app.state.koblinger)
    app.state.kjoremotor.etter_kjoring = Avviksregler(i, app.state.metadata)
    app.add_exception_handler(Avvist, _avvist)
    if i.cors_opphav_liste:
        # Tillegget kjører i addin-web og kaller API-et med Bearer-token, ikke informasjonskapsler.
        app.add_middleware(
            CORSMiddleware,
            allow_origins=i.cors_opphav_liste,
            allow_credentials=False,
            allow_methods=["GET", "POST"],
            allow_headers=["Authorization", "Content-Type"],
            max_age=600,
        )
    app.include_router(v1)
    app.include_router(admin)
    app.include_router(styring)
    if i.demo_modus:
        app.include_router(demo_ruter)
    adminweb.monter(app, i)
    demoweb.monter(app, i)
    return app
