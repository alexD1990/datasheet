"""Lager demospørringene i metadatabasen. Bare for utvikling og demo, aldri i drift.

Kjøres av compose-tjenesten `demosporringer` etter migreringene, med API-bildet og eier-adressen:

    docker compose -f deploy/docker-compose.yml run --rm demosporringer

Spørringene lages slik en analytiker og en dataansvarlig ville gjort det: `analytiker` lager
utkastet og sender det til godkjenning, `dataansvarlig` godkjenner og publiserer, og gruppen
`saksbehandlere` får tilgang. ID-ene er de faste ID-ene til testbrukerne i Keycloak-realmen.
Skriptet kan kjøres flere ganger: spørringer som finnes fra før, røres ikke.
"""

from __future__ import annotations

import os
import sys

from sqlalchemy import Connection, create_engine, text

from app import katalog
from app.katalog import ParameterDef

# Faste `sub` for testbrukerne i deploy/keycloak/datasheet-realm.json.
ANALYTIKER = "8b580b3e-0000-4000-8000-000000000002"
DATAANSVARLIG = "8b580b3e-0000-4000-8000-000000000003"

KOBLING = ("demo-varehus", "postgres", "DATASHEET_KOBLING_VAREHUS")

SPORRINGER: list[dict] = [
    {
        "navn": "Person fra fødselsnummer",
        "beskrivelse": "Navn, fødselsdato og adresse for en liste med fødselsnumre eller D-numre.",
        "domene": "Person",
        "dataklasse": "personopplysninger",
        "inn_nokkeltype": "fnr",
        "sql": (
            "SELECT p.fnr AS nokkel, p.fornavn, p.etternavn, p.fodselsdato, p.adresse, p.postnr, p.poststed\n"
            "FROM datasheet.person p\n"
            "WHERE p.fnr = ANY(:nokler)"
        ),
        "parametere": [],
        "krever_formaal": True,
        "maks_rader": 5000,
    },
    {
        "navn": "Kontoer for organisasjonsnummer",
        "beskrivelse": "Kontoer en virksomhet eier, med bank og gyldighet, for en liste med organisasjonsnumre.",
        "domene": "Konto",
        "dataklasse": "intern",
        "inn_nokkeltype": "orgnr",
        "sql": (
            "SELECT k.eier_orgnr AS nokkel, k.kontonummer, k.bank, k.kontotype, k.gyldig_fra, k.gyldig_til\n"
            "FROM datasheet.konto_eier k\n"
            "WHERE k.eier_orgnr = ANY(:nokler)\n"
            "ORDER BY k.eier_orgnr, k.kontonummer"
        ),
        "parametere": [],
        "krever_formaal": True,
        "maks_rader": 5000,
    },
    {
        "navn": "Virksomheter stiftet i en periode",
        "beskrivelse": "Virksomheter stiftet mellom to datoer, eventuelt bare én organisasjonsform.",
        "domene": "Virksomhet",
        "dataklasse": "intern",
        "inn_nokkeltype": None,
        "sql": (
            "SELECT v.orgnr, v.navn, v.orgform, v.bransje, v.stiftet, v.opphort, v.poststed\n"
            "FROM datasheet.virksomhet v\n"
            "WHERE v.stiftet BETWEEN :fra AND :til\n"
            "  AND (CAST(:orgform AS text) IS NULL OR v.orgform = :orgform)\n"
            "ORDER BY v.stiftet, v.orgnr"
        ),
        "parametere": [
            ParameterDef("fra", "dato", beskrivelse="Stiftet fra og med"),
            ParameterDef("til", "dato", beskrivelse="Stiftet til og med"),
            ParameterDef("orgform", "tekst", pakrevd=False, beskrivelse="F.eks. AS, ENK, ANS eller SA"),
        ],
        "krever_formaal": False,
        "maks_rader": 1000,
    },
]


def _kobling(conn: Connection) -> int:
    navn, dialekt, ref = KOBLING
    eksisterende = conn.execute(
        text("SELECT id FROM kobling WHERE navn = :n"), {"n": navn}
    ).scalar_one_or_none()
    return eksisterende if eksisterende is not None else katalog.opprett_kobling(conn, navn, dialekt, ref)


def main() -> int:
    url = os.environ["DATASHEET_METADATA_URL"]
    tillatte = [
        k.strip() for k in os.environ.get("DATASHEET_TILLATTE_DATAKLASSER", "").split(",") if k.strip()
    ]
    engine = create_engine(url)
    try:
        with engine.begin() as conn:
            kobling = _kobling(conn)
            for s in SPORRINGER:
                finnes = conn.execute(
                    text("SELECT id FROM sporring WHERE navn = :n"), {"n": s["navn"]}
                ).scalar()
                if finnes is not None:
                    print(f"Finnes fra før: {s['navn']} (id {finnes})")
                    continue
                sid = katalog.opprett_sporring(conn, s["navn"], ANALYTIKER, s["beskrivelse"], s["domene"])
                vid = katalog.opprett_utkast(
                    conn,
                    sporring_id=sid,
                    sql=s["sql"],
                    kobling_id=kobling,
                    dataklasse=s["dataklasse"],
                    opprettet_av=ANALYTIKER,
                    parametere=s["parametere"],
                    inn_nokkeltype=s["inn_nokkeltype"],
                )
                katalog.send_til_godkjenning(conn, vid)
                katalog.publiser(conn, vid, godkjent_av=DATAANSVARLIG, tillatte_dataklasser=tillatte)
                katalog.gi_tilgang(
                    conn,
                    sid,
                    "saksbehandlere",
                    krever_formaal=s["krever_formaal"],
                    maks_rader=s["maks_rader"],
                )
                print(f"Publisert: {s['navn']} (id {sid})")
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    sys.exit(main())
