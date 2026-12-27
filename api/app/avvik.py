"""Avviksregler (fase 3): fyller `avvik` etter hver kjøring.

Reglene kjøres i API-et rett etter at en vanlig kjøring er logget (ikke for testkjøringer), ikke
som en egen jobb: da er avviket der med en gang, det trengs ingen planlegger i sikker sone, og
reglene ser nøyaktig den raden som ble skrevet. En feil i reglene stopper aldri kjøringen
(`Kjoremotor._etter`). Hver regel gir høyst ett avvik per kjøring (`UNIQUE (kjoring_id, regel)`).

| Regel | Når | Alvorlighet |
| --- | --- | --- |
| `utenfor_arbeidstid` | utført kjøring utenfor `DATASHEET_ARBEIDSTID`/`ARBEIDSDAGER` i `DATASHEET_TIDSSONE` | lav |
| `mange_oppslag` | brukeren når `DATASHEET_AVVIK_MANGE_OPPSLAG` utførte kjøringer i løpet av `..._MINUTTER` | middels |
| `mange_nokler` | samlet nøkkel-/radvolum for brukeren når `DATASHEET_AVVIK_MANGE_NOKLER` i samme vindu | middels |
| `overvaket_nokkel` | en nøkkel eller nøkkelparameter står på en liste kunden har lagt inn (f.eks. ansatte) | høy |
| `mange_avviste` | brukeren når `DATASHEET_AVVIK_MANGE_AVVISTE` avviste forsøk i løpet av en time | middels |

`mange_oppslag` og `mange_avviste` meldes én gang per vindu og bruker, ikke for hver kjøring etter.

**Overvåkede nøkler** lagres ikke i klartekst: `overvaket_nokkel.nokkel_hash` er HMAC-SHA256 av den
normaliserte nøkkelen med loggnøkkelen. Den som leser metadatabasen, ser ikke hvem som står på
listen, men regelen kan sammenligne nøklene i loggen.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Iterable
from datetime import timedelta
from typing import Any

from sqlalchemy import Connection, Engine, text

from .config import Innstillinger
from .logg import hmac_hex
from .nokkeltyper import NOKKELTYPER, UgyldigNokkel, normaliser

log = logging.getLogger("datasheet.avvik")

REGLER = ("utenfor_arbeidstid", "mange_oppslag", "mange_nokler", "overvaket_nokkel", "mange_avviste")
UKEDAGER = ("mandag", "tirsdag", "onsdag", "torsdag", "fredag", "lørdag", "søndag")


def nokkel_hash(nokkel: bytes, nokkeltype: str, verdi: str) -> str:
    """HMAC av en normalisert nøkkel, til `overvaket_nokkel`."""
    return hmac_hex(nokkel, {"kjede": "overvaket_nokkel", "type": nokkeltype, "verdi": verdi})


def advar_om_nokkelversjon(conn: Connection, aktiv_id: str) -> list[str]:
    """Logger en tydelig advarsel når overvåkede nøkler er lagret med en annen loggnøkkel-ID."""
    gamle = [
        str(r)
        for r in conn.execute(
            text("SELECT DISTINCT nokkel_id FROM overvaket_nokkel WHERE nokkel_id <> :a ORDER BY nokkel_id"),
            {"a": aktiv_id},
        ).scalars()
    ]
    if gamle:
        log.warning(
            "Overvåkede nøkler er lagret med loggnøkkel-ID %s, men aktiv loggnøkkel er %s. "
            "Importer de overvåkede nøkkellistene på nytt med den aktive loggnøkkelen, ellers virker ikke "
            "overvåkingen.",
            ", ".join(gamle),
            aktiv_id,
        )
    return gamle


def _normaliserte(nokkeltype: str, verdier: Iterable[Any]) -> set[str]:
    ut = set()
    for v in verdier:
        try:
            ut.add(normaliser(nokkeltype, v))
        except UgyldigNokkel:
            continue
    return ut


class Avviksregler:
    def __init__(self, innstillinger: Innstillinger, metadata: Engine) -> None:
        self._i = innstillinger
        self._metadata = metadata

    def __call__(self, kjoring_id: uuid.UUID) -> None:
        with self._metadata.begin() as conn:
            k = (
                conn.execute(
                    text(
                        "SELECT k.id, k.tid, k.bruker_id, k.status, k.parametre, k.test, k.versjon_id, v.inn_nokkeltype "
                        "FROM kjoring k JOIN sporring_versjon v ON v.id = k.versjon_id WHERE k.kjoring_id = :k"
                    ),
                    {"k": kjoring_id},
                )
                .mappings()
                .first()
            )
            if k is None or k["test"]:
                return
            for regel, alvorlighet, beskrivelse in self._vurder(conn, k):
                conn.execute(
                    text(
                        "INSERT INTO avvik (kjoring_id, regel, alvorlighet, bruker_id, beskrivelse) "
                        "VALUES (:k, :r, :a, :b, :t) ON CONFLICT (kjoring_id, regel) DO NOTHING"
                    ),
                    {"k": k["id"], "r": regel, "a": alvorlighet, "b": k["bruker_id"], "t": beskrivelse},
                )
                log.info("Avvik %s for kjøring %s", regel, kjoring_id)

    def _vurder(self, conn: Connection, k: Any) -> list[tuple[str, str, str]]:
        funn: list[tuple[str, str, str]] = []
        utfort = k["status"] != "avvist"

        if utfort and k["status"] == "ok":
            lokal = k["tid"].astimezone(self._i.sone)
            fra, til = self._i.arbeidstid_fra_til
            if lokal.isoweekday() not in self._i.arbeidsdager_sett or not (fra <= lokal.time() < til):
                funn.append(
                    (
                        "utenfor_arbeidstid",
                        "lav",
                        f"Oppslag {UKEDAGER[lokal.isoweekday() - 1]} kl. {lokal:%H:%M}, utenfor arbeidstiden "
                        f"({self._i.arbeidstid}, dager {self._i.arbeidsdager}).",
                    )
                )

        if utfort:
            minutter = self._i.avvik_mange_oppslag_minutter
            if self._mange(
                conn, k, "mange_oppslag", "status <> 'avvist'", minutter, self._i.avvik_mange_oppslag
            ):
                funn.append(
                    (
                        "mange_oppslag",
                        "middels",
                        f"Minst {self._i.avvik_mange_oppslag} oppslag i løpet av {minutter} minutter.",
                    )
                )
            nokkel_minutter = self._i.nokkelvolum_minutter
            if self._mange_volum(conn, k, nokkel_minutter, self._i.avvik_mange_nokler):
                funn.append(
                    (
                        "mange_nokler",
                        "middels",
                        f"Minst {self._i.avvik_mange_nokler} nøkler eller rader i løpet av "
                        f"{nokkel_minutter} minutter.",
                    )
                )
        elif self._mange(conn, k, "mange_avviste", "status = 'avvist'", 60, self._i.avvik_mange_avviste):
            funn.append(
                (
                    "mange_avviste",
                    "middels",
                    f"Minst {self._i.avvik_mange_avviste} avviste forsøk i løpet av en time.",
                )
            )

        treff = self._overvakede(conn, k)
        if treff:
            navn = sorted({t[1] for t in treff})
            lister = ", ".join(f"«{liste}»" for liste in navn)
            antall = f"{len(treff)} nøkkel" if len(treff) == 1 else f"{len(treff)} nøkler"
            liste_tekst = "listen" if len(navn) == 1 else "listene"
            funn.append(("overvaket_nokkel", "hoy", f"Oppslag på {antall} fra {liste_tekst} {lister}."))
        return funn

    def _mange(self, conn: Connection, k: Any, regel: str, filter_: str, minutter: int, grense: int) -> bool:
        siden = k["tid"] - timedelta(minutes=minutter)
        antall = conn.execute(
            text(
                f"SELECT count(*) FROM kjoring WHERE bruker_id = :b AND NOT test AND tid > :s AND tid <= :t AND {filter_}"  # noqa: S608
            ),
            {"b": k["bruker_id"], "s": siden, "t": k["tid"]},
        ).scalar_one()
        if antall < grense:
            return False
        meldt = conn.execute(
            text(
                "SELECT 1 FROM avvik a JOIN kjoring k ON k.id = a.kjoring_id "
                "WHERE a.regel = :r AND a.bruker_id = :b AND k.tid > :s LIMIT 1"
            ),
            {"r": regel, "b": k["bruker_id"], "s": siden},
        ).first()
        return meldt is None

    def _mange_volum(self, conn: Connection, k: Any, minutter: int, grense: int) -> bool:
        siden = k["tid"] - timedelta(minutes=minutter)
        volum = conn.execute(
            text(
                "SELECT coalesce(sum("
                "CASE WHEN jsonb_typeof(parametre->'nokler') = 'array' "
                "THEN jsonb_array_length(parametre->'nokler') "
                "WHEN parametre ? 'nokler' THEN 1 ELSE 0 END "
                "+ coalesce(antall_rader, 0)), 0) "
                "FROM kjoring WHERE bruker_id = :b AND NOT test AND tid > :s AND tid <= :t "
                "AND status <> 'avvist'"
            ),
            {"b": k["bruker_id"], "s": siden, "t": k["tid"]},
        ).scalar_one()
        if int(volum) < grense:
            return False
        meldt = conn.execute(
            text(
                "SELECT 1 FROM avvik a JOIN kjoring k ON k.id = a.kjoring_id "
                "WHERE a.regel = 'mange_nokler' AND a.bruker_id = :b AND k.tid > :s LIMIT 1"
            ),
            {"b": k["bruker_id"], "s": siden},
        ).first()
        return meldt is None

    def _overvakede(self, conn: Connection, k: Any) -> list[tuple[str, str]]:
        advar_om_nokkelversjon(conn, self._i.logg_nokkel_id)
        """(nokkeltype, liste) for hver nøkkel i kjøringen som står på en liste."""
        parametre: dict[str, Any] = k["parametre"] or {}
        per_type: dict[str, set[str]] = {}
        if k["inn_nokkeltype"] and isinstance(parametre.get("nokler"), list):
            per_type.setdefault(k["inn_nokkeltype"], set()).update(
                _normaliserte(k["inn_nokkeltype"], parametre["nokler"])
            )
        for navn, type_ in conn.execute(
            text("SELECT navn, type FROM parameter WHERE versjon_id = :v AND type = ANY(:t)"),
            {"v": k["versjon_id"], "t": list(NOKKELTYPER)},
        ):
            verdi = parametre.get(navn)
            verdier = verdi if isinstance(verdi, list) else [verdi]
            per_type.setdefault(type_, set()).update(
                _normaliserte(type_, (v for v in verdier if v is not None))
            )
        treff: list[tuple[str, str]] = []
        for type_, verdier in per_type.items():
            if not verdier:
                continue
            hasher = [nokkel_hash(self._i.logg_nokkel, type_, v) for v in verdier]
            treff += [
                (r.nokkeltype, r.liste)
                for r in conn.execute(
                    text(
                        "SELECT nokkeltype, liste FROM overvaket_nokkel "
                        "WHERE nokkeltype = :t AND nokkel_hash = ANY(:h) AND nokkel_id = :nid"
                    ),
                    {"t": type_, "h": hasher, "nid": self._i.logg_nokkel_id},
                )
            ]
        return treff
