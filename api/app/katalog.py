"""Katalogen: spørringer, versjoner, parametere og tilganger.

Funksjonene her brukes av demospørringene nå og av admin-web i fase 3. Reglene håndheves i to lag:
her (SQL-kontroll, godkjente dataklasser, tydelige feilmeldinger) og i databasen (B9: låste
versjoner, lovlige overganger, ingen egen godkjenning).
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

import sqlglot
from sqlalchemy import Connection, text
from sqlglot import exp

from .nokkeltyper import NOKKELTYPER
from .sqlkontroll import UlovligSql, kontroller

PARAMETERTYPER = ("tekst", "tall", "dato", "fnr", "orgnr", "kontonr", "regnr", "kundenr", "varenr")
_PARAMETERNAVN = re.compile(r"[a-z][a-z0-9_]{0,62}")
_STATUSNAVN = {
    "utkast": "utkast",
    "til_godkjenning": "til godkjenning",
    "publisert": "publisert",
    "trukket": "trukket",
}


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
    kolonner: tuple[str, ...] = ()


def _ut_kolonner(sql: str) -> tuple[str, ...]:
    """Henter navnene på berikelseskolonnene fra SELECT-listen (uten `nokkel` og `*`)."""
    try:
        tre = sqlglot.parse_one(sql, read="postgres")
    except Exception:  # noqa: BLE001
        return ()
    if not isinstance(tre, exp.Select):
        return ()
    navn: list[str] = []
    for uttr in tre.expressions:
        if isinstance(uttr, exp.Star):
            continue
        k = uttr.alias_or_name
        if k and k.lower() != "nokkel" and k not in navn:
            navn.append(k)
    return tuple(navn)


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
    _kontroller_utkast(conn, sql, kobling_id, dataklasse, parametere, inn_nokkeltype)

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
    _lagre_parametere(conn, versjon_id, parametere)
    _legg_til_bidragsyter(conn, versjon_id, opprettet_av)
    return versjon_id


def _legg_til_bidragsyter(conn: Connection, versjon_id: int, bruker_id: str) -> None:
    """Registrerer en som har opprettet, endret eller sendt versjonen (fireøyneprinsippet)."""
    if not bruker_id:
        return
    conn.execute(
        text(
            "INSERT INTO versjon_bidragsyter (versjon_id, bruker_id) VALUES (:v, :b) "
            "ON CONFLICT (versjon_id, bruker_id) DO NOTHING"
        ),
        {"v": versjon_id, "b": bruker_id},
    )


def _kontroller_utkast(
    conn: Connection,
    sql: str,
    kobling_id: int,
    dataklasse: str,
    parametere: Sequence[ParameterDef],
    inn_nokkeltype: str | None,
) -> None:
    if inn_nokkeltype is not None and inn_nokkeltype not in NOKKELTYPER:
        raise KatalogFeil(f"ukjent nøkkeltype {inn_nokkeltype!r}")
    if not dataklasse.strip():
        raise KatalogFeil("dataklasse må fylles ut")
    navn = [p.navn for p in parametere]
    if len(set(navn)) != len(navn):
        raise KatalogFeil("to parametere har samme navn")
    for p in parametere:
        if p.type not in PARAMETERTYPER:
            raise KatalogFeil(f"parameteren {p.navn} har ukjent type {p.type!r}")
        if not _PARAMETERNAVN.fullmatch(p.navn):
            raise KatalogFeil(
                f"parameternavnet {p.navn!r} er ugyldig; bruk små bokstaver a–z, sifre og _ (ikke æøå)"
            )
    dialekt = _dialekt(conn, kobling_id)
    try:
        kontroller(sql, dialekt, navn, berikelse=inn_nokkeltype is not None)
    except UlovligSql as e:
        raise KatalogFeil(f"SQL-en besto ikke kontrollen: {e}") from None


def _lagre_parametere(conn: Connection, versjon_id: int, parametere: Sequence[ParameterDef]) -> None:
    for p in parametere:
        conn.execute(
            text(
                "INSERT INTO parameter (versjon_id, navn, type, pakrevd, er_liste, beskrivelse) "
                "VALUES (:v, :n, :t, :p, :l, :b)"
            ),
            {"v": versjon_id, "n": p.navn, "t": p.type, "p": p.pakrevd, "l": p.er_liste, "b": p.beskrivelse},
        )


def endre_utkast(
    conn: Connection,
    versjon_id: int,
    *,
    sql: str,
    kobling_id: int,
    dataklasse: str,
    parametere: Sequence[ParameterDef] = (),
    inn_nokkeltype: str | None = None,
    bruker_id: str | None = None,
) -> None:
    """Endrer et utkast etter de samme kontrollene som ved opprettelse. Låste versjoner avvises her
    med en norsk melding, og av databasen (B9) uansett."""
    v = hent_versjon(conn, versjon_id)
    if v.status != "utkast":
        raise KatalogFeil(
            f"versjon {v.versjon} er {_STATUSNAVN[v.status]} og kan ikke endres; lag en ny versjon"
        )
    _kontroller_utkast(conn, sql, kobling_id, dataklasse, parametere, inn_nokkeltype)
    conn.execute(
        text(
            "UPDATE sporring_versjon SET sql = :sql, kobling_id = :k, inn_nokkeltype = :n, dataklasse = :d "
            "WHERE id = :v AND status = 'utkast'"
        ),
        {"v": versjon_id, "sql": sql, "k": kobling_id, "n": inn_nokkeltype, "d": dataklasse},
    )
    conn.execute(text("DELETE FROM parameter WHERE versjon_id = :v"), {"v": versjon_id})
    _lagre_parametere(conn, versjon_id, parametere)
    if bruker_id is not None:
        _legg_til_bidragsyter(conn, versjon_id, bruker_id)


def ny_versjon_fra(conn: Connection, versjon_id: int, opprettet_av: str) -> int:
    """Nytt utkast som kopi av en eksisterende versjon (typisk den publiserte). Det kan bare være ett
    åpent utkast eller én versjon til godkjenning per spørring."""
    v = hent_versjon(conn, versjon_id)
    apen = conn.execute(
        text(
            "SELECT versjon, status FROM sporring_versjon WHERE sporring_id = :s "
            "AND status IN ('utkast', 'til_godkjenning') ORDER BY versjon LIMIT 1"
        ),
        {"s": v.sporring_id},
    ).first()
    if apen is not None:
        raise KatalogFeil(
            f"Spørringen har allerede versjon {apen.versjon} som {_STATUSNAVN[apen.status]}; "
            "endre eller trekk den først"
        )
    return opprett_utkast(
        conn,
        sporring_id=v.sporring_id,
        sql=v.sql,
        kobling_id=v.kobling_id,
        dataklasse=v.dataklasse,
        opprettet_av=opprettet_av,
        parametere=v.parametere,
        inn_nokkeltype=v.inn_nokkeltype,
    )


def send_til_godkjenning(conn: Connection, versjon_id: int, bruker_id: str | None = None) -> None:
    if bruker_id is not None:
        _legg_til_bidragsyter(conn, versjon_id, bruker_id)
    _sett_status(conn, versjon_id, fra="utkast", til="til_godkjenning")


def avvis(conn: Connection, versjon_id: int) -> None:
    _sett_status(conn, versjon_id, fra="til_godkjenning", til="utkast")


def trekk(conn: Connection, versjon_id: int) -> None:
    _sett_status(conn, versjon_id, fra="publisert", til="trukket")


def registrer_hendelse(
    conn: Connection,
    versjon_id: int,
    hendelse: str,
    *,
    bruker_id: str,
    bruker: str,
    begrunnelse: str | None = None,
    foreslatte_grupper: Sequence[dict[str, str]] = (),
) -> None:
    """Hendelse i godkjenningsflyten (`godkjenning`, bare tillegg)."""
    conn.execute(
        text(
            "INSERT INTO godkjenning (versjon_id, hendelse, bruker_id, bruker, begrunnelse, foreslatte_grupper) "
            "VALUES (:v, :h, :bi, :b, :g, CAST(:f AS jsonb))"
        ),
        {
            "v": versjon_id,
            "h": hendelse,
            "bi": bruker_id,
            "b": bruker,
            "g": begrunnelse,
            "f": json.dumps(list(foreslatte_grupper), ensure_ascii=False),
        },
    )


def publiser(
    conn: Connection, versjon_id: int, *, godkjent_av: str, tillatte_dataklasser: Iterable[str]
) -> None:
    """Godkjenner og publiserer en versjon som er sendt til godkjenning. SQL-en kontrolleres på nytt,
    dataklassen må være godkjent i oppsettet (B12), og forrige publiserte versjon trekkes."""
    v = hent_versjon(conn, versjon_id)
    if v.status != "til_godkjenning":
        raise KatalogFeil(f"versjonen er {_STATUSNAVN[v.status]}, ikke til godkjenning")
    if godkjent_av == v.opprettet_av:
        raise KatalogFeil("Du kan ikke godkjenne en versjon du har laget selv (fireøyneprinsippet)")
    bidragsytere = set(
        conn.execute(
            text("SELECT bruker_id FROM versjon_bidragsyter WHERE versjon_id = :v"), {"v": versjon_id}
        ).scalars()
    )
    if godkjent_av in bidragsytere:
        raise KatalogFeil("Du kan ikke godkjenne en versjon du har bidratt til selv (fireøyneprinsippet)")
    if v.dataklasse not in set(tillatte_dataklasser):
        raise KatalogFeil(f"dataklassen {v.dataklasse!r} er ikke godkjent for kanalen (B12)")
    try:
        kontroller(v.sql, v.dialekt, (p.navn for p in v.parametere), berikelse=v.inn_nokkeltype is not None)
    except UlovligSql as e:
        raise KatalogFeil(f"SQL-en besto ikke kontrollen: {e}") from None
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
    conn: Connection,
    sporring_id: int,
    ad_gruppe: str,
    *,
    krever_formaal: bool = True,
    maks_rader: int = 1000,
    visningsnavn: str = "",
) -> None:
    """Gir en gruppe tilgang, eller endrer tilgangen hvis den finnes. `ad_gruppe` er objekt-ID-en i
    Entra (navnet i Keycloak); `visningsnavn` skrives inn av dataansvarlig, fordi API-et ikke slår
    opp gruppenavn utenfor sikker sone."""
    conn.execute(
        text(
            "INSERT INTO tilgang (sporring_id, ad_gruppe, krever_formaal, maks_rader, visningsnavn) "
            "VALUES (:s, :g, :f, :m, :n) "
            "ON CONFLICT (sporring_id, ad_gruppe) DO UPDATE SET krever_formaal = :f, maks_rader = :m, visningsnavn = :n"
        ),
        {"s": sporring_id, "g": ad_gruppe, "f": krever_formaal, "m": maks_rader, "n": visningsnavn},
    )


def fjern_tilgang(conn: Connection, sporring_id: int, ad_gruppe: str) -> bool:
    return (
        conn.execute(
            text("DELETE FROM tilgang WHERE sporring_id = :s AND ad_gruppe = :g"),
            {"s": sporring_id, "g": ad_gruppe},
        ).rowcount
        == 1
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
            "bool_or(t.krever_formaal) AS krever_formaal, max(t.maks_rader) AS maks_rader, "
            "v.id AS versjon_id, v.sql AS versjon_sql "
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
            kolonner=_ut_kolonner(r.versjon_sql),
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
        naa = conn.execute(
            text("SELECT status FROM sporring_versjon WHERE id = :v"), {"v": versjon_id}
        ).scalar()
        if naa is None:
            raise KatalogFeil(f"versjon {versjon_id} finnes ikke")
        raise KatalogFeil(f"versjonen er {_STATUSNAVN.get(naa, naa)}, ikke {_STATUSNAVN[fra]}")
