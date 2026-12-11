"""Roller i admin og styring (fase 3).

Hvilke grupper som har hvilken rolle, settes i oppsettet (`DATASHEET_ANALYTIKER_GRUPPER`,
`DATASHEET_DATAANSVARLIG_GRUPPER`, `DATASHEET_STYRING_GRUPPER`): objekt-ID-er i Entra, navn i
Keycloak. Rollene gir tilgang til endepunkter under `/api/v1/admin/` og `/api/v1/styring/`, aldri
til data. Å kjøre en spørring krever fortsatt tilgang til den (B1).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, HTTPException, Request

from .config import Innstillinger
from .palogging import Bruker, hent_bruker

ROLLER = ("analytiker", "dataansvarlig", "styring")

_NAVN = {"analytiker": "analytiker", "dataansvarlig": "dataansvarlig", "styring": "styring"}


def roller(bruker: Bruker, innstillinger: Innstillinger) -> list[str]:
    grupper = set(bruker.grupper)
    return [r for r, g in innstillinger.rollegrupper.items() if grupper & g]


def krever(*tillatte: str) -> Callable[[Request, Bruker], Bruker]:
    """Avhengighet som gir brukeren hvis hun har minst én av rollene, ellers 403 på norsk."""
    ukjente = set(tillatte) - set(ROLLER)
    if ukjente:
        raise ValueError(f"ukjente roller: {ukjente}")

    def sjekk(request: Request, bruker: Annotated[Bruker, Depends(hent_bruker)]) -> Bruker:
        i: Innstillinger = request.app.state.innstillinger
        if not set(roller(bruker, i)) & set(tillatte):
            hvem = " eller ".join(_NAVN[r] for r in tillatte)
            raise HTTPException(403, f"Dette krever rollen {hvem}. Spør IT om du skal ha den.")
        return bruker

    return sjekk


Analytiker = Annotated[Bruker, Depends(krever("analytiker"))]
Dataansvarlig = Annotated[Bruker, Depends(krever("dataansvarlig"))]
Styring = Annotated[Bruker, Depends(krever("styring"))]
AdminLeser = Annotated[Bruker, Depends(krever("analytiker", "dataansvarlig"))]
StyringEllerDataansvarlig = Annotated[Bruker, Depends(krever("styring", "dataansvarlig"))]
