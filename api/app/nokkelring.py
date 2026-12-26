"""Nøkkelring for HMAC-nøkler i hash-kjedene (B15, B27).

Hver loggperiode lagrer ID-en til nøkkelen den er skrevet med (`nokkel_id`), aldri selve nøkkelen.
Nøkkelringen holder den aktive nøkkelen pluss eventuelle eldre nøkler så lenge periodene finnes.
Mangler nøkkelen for en periode, melder verifiseringen feil; perioden regnes aldri som hel.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

MIN_NOKKELLENGDE = 32
_NOKKEL_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$")


@dataclass(frozen=True)
class Nokkelring:
    aktiv_id: str
    aktiv_nokkel: bytes
    alle: dict[str, bytes]

    def hent(self, nokkel_id: str) -> bytes | None:
        return self.alle.get(nokkel_id)

    @classmethod
    def fra_enkel(cls, nokkel: bytes, aktiv_id: str = "default") -> Nokkelring:
        return cls(aktiv_id=aktiv_id, aktiv_nokkel=nokkel, alle={aktiv_id: nokkel})


def valider_nokkel_id(nokkel_id: str) -> str:
    id_ = nokkel_id.strip()
    if not _NOKKEL_ID.fullmatch(id_):
        raise ValueError(
            "ugyldig nøkkel-ID: bruk bare bokstaver, tall, punktum, bindestrek og understrek (1–100 tegn)"
        )
    return id_


def tolk_gamle_nokler(ra: str, min_lengde: int = MIN_NOKKELLENGDE) -> dict[str, bytes]:
    """Leser gamle nøkler fra enten JSON-objekt (`{"k1": "hemmelighet"}`) eller kommaseparert `id=hemmelighet`."""
    tekst = ra.strip()
    if not tekst:
        return {}
    resultat: dict[str, bytes] = {}
    if tekst.startswith("{"):
        try:
            data = json.loads(tekst)
        except json.JSONDecodeError as e:
            raise ValueError("ugyldig JSON i logg_gamle_nokler") from e
        if not isinstance(data, dict):
            raise ValueError("logg_gamle_nokler må være et JSON-objekt eller id=nokkel-par")
        for k, v in data.items():
            if not isinstance(k, str) or not isinstance(v, str):
                raise ValueError("nøkkel-ID og nøkkel må være tekst")
            id_ = valider_nokkel_id(k)
            verdi = v.strip()
            if len(verdi) < min_lengde:
                raise ValueError(f"gammel nøkkel {id_!r} må ha minst {min_lengde} tegn")
            resultat[id_] = verdi.encode("utf-8")
        return resultat

    for del_ in (d.strip() for d in tekst.split(",") if d.strip()):
        if "=" not in del_:
            raise ValueError("bruk formatet id=nokkel i logg_gamle_nokler")
        k, v = del_.split("=", 1)
        id_ = valider_nokkel_id(k)
        verdi = v.strip()
        if len(verdi) < min_lengde:
            raise ValueError(f"gammel nøkkel {id_!r} må ha minst {min_lengde} tegn")
        resultat[id_] = verdi.encode("utf-8")
    return resultat


def som_nokkelring(nokkel: bytes | Nokkelring) -> Nokkelring:
    if isinstance(nokkel, Nokkelring):
        return nokkel
    return Nokkelring.fra_enkel(nokkel)
