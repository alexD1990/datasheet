"""Katalogen: spørringer, versjoner, parametere og tilganger.

Funksjonene her brukes av demospørringene nå og av admin-web i fase 3. Reglene håndheves i to lag:
her (SQL-kontroll, godkjente dataklasser, tydelige feilmeldinger) og i databasen (B9: låste
versjoner, lovlige overganger, ingen egen godkjenning).
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

from sqlalchemy import Connection, text

from .nokkeltyper import NOKKELTYPER
from .sqlkontroll import kontroller

PARAMETERTYPER = ("tekst", "tall", "dato", "fnr", "orgnr", "kontonr")


class KatalogFeil(ValueError):
    """Endringen i katalogen kan ikke gjøres. Meldingen er på norsk."""


@dataclass(frozen=True)
class ParameterDef:
    navn: str
    type: str
    pakrevd: bool = True
    er_liste: bool = False
    beskrivelse: str = ""


@dataclass(frozen=True)
class Versjon:
    id: int
    sporring_id: int
    versjon: int
    sql: str
    kobling_id: int
    dialekt: str
    hemmelighet_ref: str
    status: str
    inn_nokkeltype: str | None
    dataklasse: str
    opprettet_av: str
    parametere: tuple[ParameterDef, ...] = field(default=())


@dataclass(frozen=True)
class KatalogOppforing:
    id: int
    navn: str
    beskrivelse: str
    domene: str | None
    versjon: int
    inn_nokkeltype: str | None
    dataklasse: str
    krever_formaal: bool
    maks_rader: int
    parametere: tuple[ParameterDef, ...]


# --- opprette og endre ---


def opprett_kobling(conn: Connection, navn: str, dialekt: str, hemmelighet_ref: str) -> int:
    return conn.execute(
        text("INSERT INTO kobling (navn, dialekt, hemmelighet_ref) VALUES (:n, :d, :h) RETURNING id"),
        {"n": navn, "d": dialekt, "h": hemmelighet_ref},
    ).scalar_one()


def opprett_sporring(
    conn: Connection, navn: str, eier: str, beskrivelse: str = "", domene: str | None = None
) -> int:
    return conn.execute(
        text("INSERT INTO sporring (navn, beskrivelse, domene, eier) VALUES (:n, :b, :d, :e) RETURNING id"),
        {"n": navn, "b": beskrivelse, "d": domene, "e": eier},
    ).scalar_one()


def opprett_utkast(
    conn: Connection,
    *,
    sporring_id: int,
    sql: str,
    kobling_id: int,
    dataklasse: str,
    opprettet_av: str,
    parametere: Sequence[ParameterDef] = (),
    inn_nokkeltype: str | None = None,
) -> int:
    """Lagrer et nytt utkast etter SQL-kontroll. `opprettet_av` er `bruker_id` (B10)."""
    if inn_nokkeltype is not None and inn_nokkeltype not in NOKKELTYPER:
        raise KatalogFeil(f"ukjent nøkkeltype {inn_nokkeltype!r}")
    if not dataklasse.strip():
        raise KatalogFeil("dataklasse må fylles ut")
    for p in parametere:
        if p.type not in PARAMETERTYPER:
            raise KatalogFeil(f"parameteren {p.navn} har ukjent type {p.type!r}")
    dialekt = _dialekt(conn, kobling_id)
    kontroller(sql, dialekt, (p.navn for p in parametere), berikelse=inn_nokkeltype is not None)

    versjon = conn.execute(
        text("SELECT coalesce(max(versjon), 0) + 1 FROM sporring_versjon WHERE sporring_id = :s"),
        {"s": sporring_id},
    ).scalar_one()
    versjon_id = conn.execute(
        text(
            "INSERT INTO sporring_versjon (sporring_id, versjon, sql, kobling_id, inn_nokkeltype, dataklasse, "
            "opprettet_av) VALUES (:s, :v, :sql, :k, :n, :d, :o) RETURNING id"
        ),
        {
            "s": sporring_id,
            "v": versjon,
            "sql": sql,
            "k": kobling_id,
            "n": inn_nokkeltype,
            "d": dataklasse,
            "o": opprettet_av,
        },
    ).scalar_one()
    for p in parametere:
        conn.execute(
            text(
                "INSERT INTO parameter (versjon_id, navn, type, pakrevd, er_liste, beskrivelse) "
                "VALUES (:v, :n, :t, :p, :l, :b)"
            ),
            {"v": versjon_id, "n": p.navn, "t": p.type, "p": p.pakrevd, "l": p.er_liste, "b": p.beskrivelse},
        )
    return versjon_id


def send_til_godkjenning(conn: Connection, versjon_id: int) -> None:
    _sett_status(conn, versjon_id, fra="utkast", til="til_godkjenning")


def avvis(conn: Connection, versjon_id: int) -> None:
    _sett_status(conn, versjon_id, fra="til_godkjenning", til="utkast")


def trekk(conn: Connection, versjon_id: int) -> None:
    _sett_status(conn, versjon_id, fra="publisert", til="trukket")


def publiser(
    conn: Connection, versjon_id: int, *, godkjent_av: str, tillatte_dataklasser: Iterable[str]
) -> None:
    """Godkjenner og publiserer en versjon som er sendt til godkjenning. SQL-en kontrolleres på nytt,
    dataklassen må være godkjent i oppsettet (B12), og forrige publiserte versjon trekkes."""
    v = hent_versjon(conn, versjon_id)
    if v.status != "til_godkjenning":
        raise KatalogFeil(f"versjonen er {v.status}, ikke til godkjenning")
    if godkjent_av == v.opprettet_av:
        raise KatalogFeil("ingen kan godkjenne sin egen versjon")
    if v.dataklasse not in set(tillatte_dataklasser):
        raise KatalogFeil(f"dataklassen {v.dataklasse!r} er ikke godkjent for kanalen (B12)")
    kontroller(v.sql, v.dialekt, (p.navn for p in v.parametere), berikelse=v.inn_nokkeltype is not None)
    forrige = conn.execute(
        text("SELECT id FROM sporring_versjon WHERE sporring_id = :s AND status = 'publisert' FOR UPDATE"),
        {"s": v.sporring_id},
    ).scalar_one_or_none()
    if forrige is not None:
        trekk(conn, forrige)
    conn.execute(
        text(
            "UPDATE sporring_versjon SET status = 'publisert', godkjent_av = :g, godkjent = now() "
            "WHERE id = :v AND status = 'til_godkjenning'"
        ),
        {"v": versjon_id, "g": godkjent_av},
    )


def gi_tilgang(
    conn: Connection, sporring_id: int, ad_gruppe: str, *, krever_formaal: bool = True, maks_rader: int = 1000
) -> None:
    conn.execute(
        text(
            "INSERT INTO tilgang (sporring_id, ad_gruppe, krever_formaal, maks_rader) VALUES (:s, :g, :f, :m) "
            "ON CONFLICT (sporring_id, ad_gruppe) DO UPDATE SET krever_formaal = :f, maks_rader = :m"
        ),
        {"s": sporring_id, "g": ad_gruppe, "f": krever_formaal, "m": maks_rader},
    )


# --- lese ---

_VERSJON_SQL = (
    "SELECT v.id, v.sporring_id, v.versjon, v.sql, v.kobling_id, k.dialekt, k.hemmelighet_ref, v.status, "
    "v.inn_nokkeltype, v.dataklasse, v.opprettet_av FROM sporring_versjon v JOIN kobling k ON k.id = v.kobling_id "
)


def _parametere(conn: Connection, versjon_id: int) -> tuple[ParameterDef, ...]:
    rader = conn.execute(
        text(
            "SELECT navn, type, pakrevd, er_liste, beskrivelse FROM parameter WHERE versjon_id = :v ORDER BY id"
        ),
        {"v": versjon_id},
    ).all()
    return tuple(ParameterDef(*r) for r in rader)


def hent_versjon(conn: Connection, versjon_id: int) -> Versjon:
    rad = conn.execute(text(_VERSJON_SQL + "WHERE v.id = :v"), {"v": versjon_id}).first()
    if rad is None:
        raise KatalogFeil(f"versjon {versjon_id} finnes ikke")
    return Versjon(*rad, parametere=_parametere(conn, versjon_id))


def hent_publisert(conn: Connection, sporring_id: int) -> Versjon | None:
    rad = conn.execute(
        text(_VERSJON_SQL + "WHERE v.sporring_id = :s AND v.status = 'publisert'"), {"s": sporring_id}
    ).first()
    return None if rad is None else Versjon(*rad, parametere=_parametere(conn, rad.id))


def hent_katalog(
    conn: Connection,
    grupper: Sequence[str],
    tillatte_dataklasser: Iterable[str],
    nokkeltype: str | None = None,
    sporring_id: int | None = None,
) -> list[KatalogOppforing]:
    """Publiserte spørringer som minst én av gruppene har tilgang til, med godkjent dataklasse.
    Med `sporring_id`: bare den spørringen (tom liste hvis brukeren ikke kan se den)."""
    rader = conn.execute(
        text(
            "SELECT s.id, s.navn, s.beskrivelse, s.domene, v.versjon, v.inn_nokkeltype, v.dataklasse, "
            "bool_or(t.krever_formaal) AS krever_formaal, max(t.maks_rader) AS maks_rader, v.id AS versjon_id "
            "FROM sporring s JOIN sporring_versjon v ON v.sporring_id = s.id AND v.status = 'publisert' "
            "JOIN tilgang t ON t.sporring_id = s.id AND t.ad_gruppe = ANY(:grupper) "
            "WHERE v.dataklasse = ANY(:klasser) "
            "AND (CAST(:nokkeltype AS text) IS NULL OR v.inn_nokkeltype = :nokkeltype) "
            "AND (CAST(:sporring_id AS integer) IS NULL OR s.id = :sporring_id) "
            "GROUP BY s.id, v.id ORDER BY s.navn"
        ),
        {
            "grupper": list(grupper),
            "klasser": list(tillatte_dataklasser),
            "nokkeltype": nokkeltype,
            "sporring_id": sporring_id,
        },
    ).all()
    return [
        KatalogOppforing(
            id=r.id,
            navn=r.navn,
            beskrivelse=r.beskrivelse,
            domene=r.domene,
            versjon=r.versjon,
            inn_nokkeltype=r.inn_nokkeltype,
            dataklasse=r.dataklasse,
            krever_formaal=r.krever_formaal,
            maks_rader=r.maks_rader,
            parametere=_parametere(conn, r.versjon_id),
        )
        for r in rader
    ]


def _dialekt(conn: Connection, kobling_id: int) -> str:
    dialekt = conn.execute(
        text("SELECT dialekt FROM kobling WHERE id = :k"), {"k": kobling_id}
    ).scalar_one_or_none()
    if dialekt is None:
        raise KatalogFeil(f"kobling {kobling_id} finnes ikke")
    return dialekt


def _sett_status(conn: Connection, versjon_id: int, *, fra: str, til: str) -> None:
    endret = conn.execute(
        text("UPDATE sporring_versjon SET status = :til WHERE id = :v AND status = :fra"),
        {"v": versjon_id, "fra": fra, "til": til},
    ).rowcount
    if endret != 1:
        raise KatalogFeil(f"versjon {versjon_id} er ikke {fra}")
