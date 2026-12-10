"""Ruter for Datasheet API. Alle ruter ligger under `/api/v1/`.

Start med `uvicorn --factory app.main:lag_app`.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from .config import Innstillinger
from .palogging import Bruker, Nokkelsett, Tokenkontroll, hent_bruker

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


@v1.get("/meg")
def meg(bruker: Annotated[Bruker, Depends(hent_bruker)]) -> Bruker:
    """Hvem tokenet tilhører og hvilke grupper det gir. Grunnmur for tilgangsstyringen i fase 1."""
    return bruker


def lag_app(innstillinger: Innstillinger | None = None) -> FastAPI:
    i = innstillinger or Innstillinger()  # type: ignore[call-arg]  # leses fra miljøet

    @asynccontextmanager
    async def levetid(app: FastAPI) -> AsyncIterator[None]:
        yield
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
    app.state.tokenkontroll = Tokenkontroll(
        i,
        Nokkelsett(jwks_url=i.oidc_jwks_url, jwks_fil=i.oidc_jwks_fil, levetid_s=i.oidc_nokkel_levetid_s),
    )
    app.include_router(v1)
    return app
