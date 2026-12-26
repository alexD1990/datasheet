"""Skjema-utforsker, syntetisk forhåndsvisning og ad-hoc SQL-testkjøring for analytikere (D4).

- `hent_skjemaer`: leser hovedgrupper (skjemaer), tabeller/views og kolonner fra `information_schema`
  via den eksisterende lesekoblingen.
- `syntetisk_forhandsvisning`: genererer 5 realistiske, fiktive eksempelrader utelukkende fra
  kolonnenavn og datatyper i `information_schema` — kjører ALDRI `SELECT` mot selve tabellen.
- `kjor_sql_test`: validerer SQL med `sqlkontroll.kontroller` (kun én `SELECT`/`WITH`) og kjører
  med bundne parametere, tidsavbrudd og lav radgrense.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import Engine, text

from . import sqlkontroll
from .koblinger import Kobling


class UgyldigSql(ValueError):
    """SQL-en ble avvist av sqlkontroll."""


SYSTEMSKJEMAER = frozenset({"pg_catalog", "information_schema", "public"})


@dataclass(frozen=True)
class KolonneInfo:
    navn: str
    datatype: str
    kan_vaere_null: bool


@dataclass(frozen=True)
class TabellInfo:
    navn: str
    type: str
    kolonner: list[KolonneInfo]


@dataclass(frozen=True)
class SkjemaInfo:
    skjema: str
    beskrivelse: str
    tabeller: list[TabellInfo]


def hent_skjemaer(varehus_engine: Engine) -> list[SkjemaInfo]:
    """Returnerer alle synlige skjemaer (hovedgrupper) med tabeller/views og kolonner."""
    with varehus_engine.connect() as conn:
        skjema_beskrivelser = {
            r["nspname"]: r["beskrivelse"] or ""
            for r in conn.execute(
                text(
                    "SELECT n.nspname, obj_description(n.oid, 'pg_namespace') AS beskrivelse "
                    "FROM pg_namespace n "
                    "WHERE n.nspname NOT LIKE 'pg_%' AND n.nspname <> 'information_schema' "
                    "  AND n.nspname <> 'public' "
                    "  AND has_schema_privilege(n.nspname, 'USAGE') "
                    "ORDER BY n.nspname"
                )
            ).mappings()
        }
        tabell_rader = (
            conn.execute(
                text(
                    "SELECT table_schema, table_name, table_type "
                    "FROM information_schema.tables "
                    "WHERE table_schema NOT IN ('pg_catalog', 'information_schema', 'public') "
                    "ORDER BY table_schema, table_name"
                )
            )
            .mappings()
            .all()
        )
        kolonne_rader = (
            conn.execute(
                text(
                    "SELECT table_schema, table_name, column_name, data_type, is_nullable "
                    "FROM information_schema.columns "
                    "WHERE table_schema NOT IN ('pg_catalog', 'information_schema', 'public') "
                    "ORDER BY table_schema, table_name, ordinal_position"
                )
            )
            .mappings()
            .all()
        )

    kolonner_per_tabell: dict[tuple[str, str], list[KolonneInfo]] = {}
    for k in kolonne_rader:
        nokkel = (str(k["table_schema"]), str(k["table_name"]))
        kolonner_per_tabell.setdefault(nokkel, []).append(
            KolonneInfo(
                navn=str(k["column_name"]),
                datatype=str(k["data_type"]),
                kan_vaere_null=str(k["is_nullable"]).upper() == "YES",
            )
        )

    tabeller_per_skjema: dict[str, list[TabellInfo]] = {}
    for t in tabell_rader:
        s = str(t["table_schema"])
        if s not in skjema_beskrivelser:
            continue
        tn = str(t["table_name"])
        tabeller_per_skjema.setdefault(s, []).append(
            TabellInfo(
                navn=tn,
                type=str(t["table_type"]),
                kolonner=kolonner_per_tabell.get((s, tn), []),
            )
        )

    return [
        SkjemaInfo(skjema=s, beskrivelse=besk, tabeller=tabeller_per_skjema[s])
        for s, besk in skjema_beskrivelser.items()
        if s in tabeller_per_skjema
    ]


_FNR_EKSEMPLER = ("01819012345", "15858423456", "22897834567", "08829545678", "19918856789")
_ORGNR_EKSEMPLER = ("912345678", "923456789", "934567890", "945678901", "956789012")
_KONTO_EKSEMPLER = ("12345678903", "23456789014", "34567890125", "45678901236", "56789012347")
_REGNR_EKSEMPLER = ("EL90123", "AB12345", "EV44210", "DN77801", "SU30912")
_FORNAVN = ("Ola", "Kari", "Per", "Ingrid", "Marte")
_ETTERNAVN = ("Nordmann", "Solberg", "Bakken", "Halvorsen", "Lind")
_POSTSTEDER = ("Oslo", "Bergen", "Trondheim", "Stavanger", "Tromsø")
_VIRKSOMHETER = ("Eksempel Bygg AS", "Nordlys Handel AS", "Fjord Service AS", "Vest Tek AS", "Sørli Drift AS")


def _syntetisk_verdi(kolonne: str, datatype: str, idx: int) -> Any:
    k = kolonne.lower()
    dt = datatype.lower()
    if "fnr" in k:
        return _FNR_EKSEMPLER[idx % len(_FNR_EKSEMPLER)]
    if "orgnr" in k:
        return _ORGNR_EKSEMPLER[idx % len(_ORGNR_EKSEMPLER)]
    if "konto" in k:
        return _KONTO_EKSEMPLER[idx % len(_KONTO_EKSEMPLER)]
    if "regnr" in k:
        return _REGNR_EKSEMPLER[idx % len(_REGNR_EKSEMPLER)]
    if "kundenr" in k:
        return f"K-{100001 + idx}"
    if "varenr" in k:
        return f"SKU-{1001 + idx}"
    if "ordrenr" in k:
        return f"ORD-2026-{501 + idx}"
    if "saksnr" in k:
        return f"SK-2026-{101 + idx}"
    if "returnr" in k:
        return f"RET-2026-0{idx + 1}"
    if "fornavn" in k:
        return _FORNAVN[idx % len(_FORNAVN)]
    if "etternavn" in k:
        return _ETTERNAVN[idx % len(_ETTERNAVN)]
    if "virksomhet" in k or "leverandor" in k or "verksted" in k:
        return _VIRKSOMHETER[idx % len(_VIRKSOMHETER)]
    if "navn" in k:
        return f"{_FORNAVN[idx % len(_FORNAVN)]} {_ETTERNAVN[idx % len(_ETTERNAVN)]}"
    if "poststed" in k or "kommune" in k:
        return _POSTSTEDER[idx % len(_POSTSTEDER)]
    if "postnr" in k:
        return f"0{idx + 1}50"
    if "adresse" in k:
        return f"Eksempelveien {10 + idx}"
    if "status" in k:
        return ("aktiv", "ferdig", "under_behandling", "normal", "levert")[idx % 5]
    if "alvorlighet" in k or "risiko" in k:
        return ("lav", "middels", "lav", "høy", "middels")[idx % 5]
    if "date" in dt or "dato" in k or "frist" in k or "stiftet" in k:
        return f"2026-0{(idx % 9) + 1}-1{idx}"
    if "timestamp" in dt:
        return f"2026-0{(idx % 9) + 1}-1{idx}T10:15:00+00:00"
    if "bool" in dt:
        return idx % 2 == 0
    if "numeric" in dt or "double" in dt or "real" in dt or "pst" in k:
        return round(4.5 + idx * 0.4, 2)
    if "int" in dt:
        if (
            "nok" in k
            or "belop" in k
            or "pris" in k
            or "saldo" in k
            or "ramme" in k
            or "verdi" in k
            or "takst" in k
        ):
            return (idx + 1) * 12500
        if "km" in k:
            return 25000 + idx * 14000
        if "ar" in k:
            return 2020 + idx
        return idx + 1
    return f"eksempel_{kolonne}_{idx + 1}"


def syntetisk_forhandsvisning(
    varehus_engine: Engine, skjema: str, tabell: str, antall_rader: int = 5
) -> dict[str, Any] | None:
    """Bygger en syntetisk forhåndsvisning KUN fra `information_schema.columns` (leser aldri tabellen)."""
    if skjema in SYSTEMSKJEMAER:
        return None
    with varehus_engine.connect() as conn:
        kolonner = (
            conn.execute(
                text(
                    "SELECT column_name, data_type "
                    "FROM information_schema.columns "
                    "WHERE table_schema = :s AND table_name = :t "
                    "ORDER BY ordinal_position"
                ),
                {"s": skjema, "t": tabell},
            )
            .mappings()
            .all()
        )
    if not kolonner:
        return None
    kolonnenavn = [str(k["column_name"]) for k in kolonner]
    datatyper = [str(k["data_type"]) for k in kolonner]
    rader = [
        [_syntetisk_verdi(kn, dt, idx) for kn, dt in zip(kolonnenavn, datatyper, strict=True)]
        for idx in range(antall_rader)
    ]
    return {
        "skjema": skjema,
        "tabell": tabell,
        "syntetisk": True,
        "merknad": "Syntetisk forhåndsvisning generert fra metadata — ingen ekte rader er lest fra databasen.",
        "kolonner": kolonnenavn,
        "rader": rader,
    }


def kjor_sql_test(
    kobling: Kobling,
    dialekt: str,
    sql: str,
    parametre: dict[str, Any],
    *,
    maks_rader: int = 50,
    tidsavbrudd_s: float = 15.0,
) -> dict[str, Any]:
    """Validerer og kjører en ad-hoc SELECT/WITH-testspørring for analytiker med lav radgrense."""
    try:
        sqlkontroll.kontroller(sql, dialekt, set(parametre), berikelse=False)
    except sqlkontroll.UlovligSql as e:
        raise UgyldigSql(str(e)) from None
    resultat = kobling.kjor(
        sql,
        parametre,
        maks_rader=min(maks_rader, 50),
        tidsavbrudd_s=tidsavbrudd_s,
        kjoring_id=uuid.uuid4(),
    )
    return {
        "kolonner": list(resultat.kolonner),
        "rader": [list(rad) for rad in resultat.rader],
        "avkortet": resultat.avkortet,
        "antall_rader": len(resultat.rader),
    }
