"""Lager demospørringene i metadatabasen. Bare for utvikling og demo, aldri i drift.

Kjøres av compose-tjenesten `demosporringer` etter migreringene, med API-bildet og eier-adressen:

    docker compose -f deploy/docker-compose.yml run --rm demosporringer

Spørringene lages slik en analytiker og en dataansvarlig ville gjort det: `analytiker` lager
utkastet og sender det til godkjenning, `dataansvarlig` godkjenner og publiserer, og saksbehandlergruppen
får tilgang. ID-ene er de faste ID-ene til testbrukerne i Keycloak-realmen.

Gruppen som får tilgang, er `saksbehandlere` (gruppenavnet i Keycloak). I et miljø med Entra ID
settes den med `DATASHEET_DEMO_SAKSBEHANDLER_GRUPPE` (objekt-ID-en til gruppen) og
`DATASHEET_DEMO_SAKSBEHANDLER_GRUPPE_NAVN` (visningsnavnet). Spørringer som finnes fra før, får ikke
ny gruppe; bytt gruppe ved å starte fra tomme volumer eller i et eget compose-prosjekt.
Skriptet kan kjøres flere ganger: spørringer som finnes fra før, røres ikke.

Fra fase 3 lager det også noe å vise i admin-web:

- et **utkast** («Stiftelse og nedleggelse for organisasjonsnummer») som analytikeren arbeider med,
- en **versjon til godkjenning** («Personer etter postnummer») med foreslått gruppe,
- en liste med **overvåkede nøkler** («Ansatte (demo)», det 11. fødselsnummeret i varehuset) og
  noen kjøringer som gir **avvik**: et oppslag på den ansatte og to avviste forsøk.

De publiserte spørringene er laget så tillegget kan prøves helt uten terminalen: en spørring som
henter personer med fødselsnummer («Personer på et poststed», med valgfri født etter-dato) og en
berikelse for organisasjonsnumre som gir høyst én rad per nøkkel («Virksomhet fra
organisasjonsnummer»). Utkastet og versjonen til godkjenning har egne navn, så de ikke forveksles med dem.

Kjøringene går gjennom kjøremotoren med loggnøkkelen, som ekte kjøringer, og logges som
`saksbehandler`. De lages bare hvis det ikke finnes avvik fra før.
"""

from __future__ import annotations

import os
import sys

from sqlalchemy import Connection, Engine, create_engine, text

from app import katalog
from app.avvik import Avviksregler, nokkel_hash
from app.config import Innstillinger
from app.katalog import ParameterDef
from app.kjoring import Avvist, Kjoremotor, Koblingslager
from app.palogging import Bruker

# Faste `sub` for testbrukerne i deploy/keycloak/datasheet-realm.json.
SAKSBEHANDLER = "8b580b3e-0000-4000-8000-000000000001"
ANALYTIKER = "8b580b3e-0000-4000-8000-000000000002"
DATAANSVARLIG = "8b580b3e-0000-4000-8000-000000000003"

STANDARD_GRUPPE = "saksbehandlere"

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
    {
        "navn": "Personer på et poststed",
        "beskrivelse": "Personer med fødselsnummer som bor på et poststed, valgfritt født etter en dato.",
        "domene": "Person",
        "dataklasse": "personopplysninger",
        "inn_nokkeltype": None,
        "sql": (
            "SELECT p.fnr, p.fornavn, p.etternavn, p.fodselsdato, p.adresse, p.postnr, p.poststed\n"
            "FROM datasheet.person p\n"
            "WHERE p.poststed = :poststed\n"
            "  AND (CAST(:fodt_etter AS date) IS NULL OR p.fodselsdato > :fodt_etter)\n"
            "ORDER BY p.fnr"
        ),
        "parametere": [
            ParameterDef("poststed", "tekst", beskrivelse="Poststed, f.eks. Sørli"),
            ParameterDef(
                "fodt_etter", "dato", pakrevd=False, beskrivelse="Bare personer født etter denne datoen"
            ),
        ],
        "krever_formaal": True,
        "maks_rader": 5000,
    },
    {
        "navn": "Virksomhet fra organisasjonsnummer",
        "beskrivelse": "Navn, organisasjonsform, bransje og poststed for en liste med organisasjonsnumre.",
        "domene": "Virksomhet",
        "dataklasse": "intern",
        "inn_nokkeltype": "orgnr",
        # orgnr er unikt i varehuset, så hver nøkkel gir høyst én rad (ellers fylles ingen verdier, B19).
        "sql": (
            "SELECT v.orgnr AS nokkel, v.navn, v.orgform, v.bransje, v.poststed\n"
            "FROM datasheet.virksomhet v\n"
            "WHERE v.orgnr = ANY(:nokler)"
        ),
        "parametere": [],
        "krever_formaal": False,
        "maks_rader": 5000,
    },
]


# Demo-modus (D2): ekstra bransjespørringer som publiseres når DATASHEET_DEMO_MODUS=1.
BRANSJE_SPORRINGER: list[dict[str, object]] = [
    {
        "navn": "Personinfo og relasjoner fra fødselsnummer",
        "beskrivelse": "Generell personinfo (navn, adresse, sivilstatus) samt familierelasjoner (barn, foreldre, søsken, ektefelle).",
        "domene": "Person",
        "dataklasse": "personopplysninger",
        "inn_nokkeltype": "fnr",
        "sql": (
            "SELECT fnr AS nokkel, fornavn, etternavn, fodselsdato, adresse, postnr, poststed, "
            "sivilstatus, relasjoner\n"
            "FROM offentlig.person_profil\n"
            "WHERE fnr = ANY(:nokler)"
        ),
        "parametere": [],
        "krever_formaal": False,
        "maks_rader": 2000,
    },
    {
        "navn": "Kontoeier og disponent fra kontonummer",
        "beskrivelse": "Hvem som eier kontoen, disponent (med fødselsnummer for videre søk), bank, kontotype og status.",
        "domene": "Bank og konto",
        "dataklasse": "personopplysninger",
        "inn_nokkeltype": "kontonr",
        "sql": (
            "SELECT kontonummer AS nokkel, eier_navn, eier_fnr, disponent_navn, disponent_fnr, "
            "bank, kontotype, opprettet, status\n"
            "FROM bank_kreditt.konto_detalj\n"
            "WHERE kontonummer = ANY(:nokler)"
        ),
        "parametere": [],
        "krever_formaal": False,
        "maks_rader": 2000,
    },
    {
        "navn": "Kjøretøy fra kjennemerke",
        "beskrivelse": "Merke, modell, årsmodell, drivstoff, EU-frist, siste km-stand, eier og eiers fødselsnummer.",
        "domene": "Bilverksted",
        "dataklasse": "intern",
        "inn_nokkeltype": "regnr",
        "sql": (
            "SELECT regnr AS nokkel, merke, modell, arsmodell, drivstoff, eu_frist, siste_km, eier_navn, eier_fnr\n"
            "FROM bilverksted.kjoretoy\n"
            "WHERE regnr = ANY(:nokler)"
        ),
        "parametere": [],
        "krever_formaal": False,
        "maks_rader": 2000,
    },
    {
        "navn": "Kundeoversikt fra kundenummer",
        "beskrivelse": "Navn, segment, lojalitetsnivå, poststed, totalomsetning og antall ordre for kunder.",
        "domene": "Nettbutikk",
        "dataklasse": "intern",
        "inn_nokkeltype": "kundenr",
        "sql": (
            "SELECT kundenr AS nokkel, navn, segment, lojalitetsniva, poststed, total_omsetning_nok, antall_ordre\n"
            "FROM nettbutikk.kunde\n"
            "WHERE kundenr = ANY(:nokler)"
        ),
        "parametere": [],
        "krever_formaal": False,
        "maks_rader": 2000,
    },
    {
        "navn": "Produkt og lagerstatus fra varenummer",
        "beskrivelse": "Produktnavn, kategori, pris, lagerantall og leverandør for en liste med SKU-varenumre.",
        "domene": "Nettbutikk",
        "dataklasse": "intern",
        "inn_nokkeltype": "varenr",
        "sql": (
            "SELECT varenr AS nokkel, navn, kategori, pris_nok, lagerantall, leverandor\n"
            "FROM nettbutikk.produkt\n"
            "WHERE varenr = ANY(:nokler)"
        ),
        "parametere": [],
        "krever_formaal": False,
        "maks_rader": 2000,
    },
    {
        "navn": "Kredittengasjement fra fødselsnummer",
        "beskrivelse": "Utlånsprodukt, ramme, saldo, rente og status fra bankens kredittregister.",
        "domene": "Bank og kreditt",
        "dataklasse": "personopplysninger",
        "inn_nokkeltype": "fnr",
        "sql": (
            "SELECT fnr AS nokkel, engasjement_id, produkttype, ramme_nok, saldo_nok, rente_pst, status\n"
            "FROM bank_kreditt.engasjement\n"
            "WHERE fnr = ANY(:nokler)"
        ),
        "parametere": [],
        "krever_formaal": False,
        "maks_rader": 2000,
    },
    {
        "navn": "Transaksjonsoppsummering fra kontonummer",
        "beskrivelse": "Bank, kontotype, antall og sum inn/ut siste 90 dager samt utenlandstransaksjoner.",
        "domene": "Bank og kreditt",
        "dataklasse": "personopplysninger",
        "inn_nokkeltype": "kontonr",
        "sql": (
            "SELECT kontonummer AS nokkel, bank, kontotype, antall_inn_90d, antall_ut_90d, "
            "sum_inn_90d_nok, sum_ut_90d_nok, antall_utland_90d\n"
            "FROM bank_kreditt.transaksjon_oppsummering\n"
            "WHERE kontonummer = ANY(:nokler)"
        ),
        "parametere": [],
        "krever_formaal": False,
        "maks_rader": 2000,
    },
]


def saksbehandlergruppe() -> tuple[str, str, str]:
    """Gruppen som får tilgang: (gruppe, visningsnavn på tilgangen, visningsnavn i forslaget).

    Uten oppsett er det som før: gruppenavnet `saksbehandlere`, uten visningsnavn på tilgangen."""
    gruppe = os.environ.get("DATASHEET_DEMO_SAKSBEHANDLER_GRUPPE", "").strip() or STANDARD_GRUPPE
    navn = os.environ.get("DATASHEET_DEMO_SAKSBEHANDLER_GRUPPE_NAVN", "").strip()
    return gruppe, navn, navn or "Saksbehandlere"


# Fase 3: et utkast og en versjon til godkjenning, så admin-web har noe å vise.
UTKAST = {
    "navn": "Stiftelse og nedleggelse for organisasjonsnummer",
    "beskrivelse": "Når en virksomhet ble stiftet og eventuelt opphørt, for en liste med organisasjonsnumre.",
    "domene": "Virksomhet",
    "dataklasse": "intern",
    "inn_nokkeltype": "orgnr",
    "sql": (
        "SELECT v.orgnr AS nokkel, v.stiftet, v.opphort\n"
        "FROM datasheet.virksomhet v\n"
        "WHERE v.orgnr = ANY(:nokler)"
    ),
    "parametere": [],
}
TIL_GODKJENNING = {
    "navn": "Personer etter postnummer",
    "beskrivelse": "Personer med et bestemt postnummer, valgfritt født etter en dato.",
    "domene": "Person",
    "dataklasse": "personopplysninger",
    "inn_nokkeltype": None,
    "sql": (
        "SELECT p.fnr, p.fornavn, p.etternavn, p.fodselsdato, p.postnr, p.poststed\n"
        "FROM datasheet.person p\n"
        "WHERE p.postnr = :postnr\n"
        "  AND (CAST(:fodt_etter AS date) IS NULL OR p.fodselsdato > :fodt_etter)\n"
        "ORDER BY p.fnr"
    ),
    "parametere": [
        ParameterDef("postnr", "tekst", beskrivelse="Postnummer, f.eks. 6150"),
        ParameterDef(
            "fodt_etter", "dato", pakrevd=False, beskrivelse="Bare personer født etter denne datoen"
        ),
    ],
}
OVERVAKET_LISTE = "Ansatte (demo)"


def _utkast(conn: Connection, kobling: int, s: dict, send: bool) -> None:
    if conn.execute(text("SELECT 1 FROM sporring WHERE navn = :n"), {"n": s["navn"]}).first():
        print(f"Finnes fra før: {s['navn']}")
        return
    gruppe, _, forslagsnavn = saksbehandlergruppe()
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
    if send:
        katalog.send_til_godkjenning(conn, vid)
        katalog.registrer_hendelse(
            conn,
            vid,
            "sendt",
            bruker_id=ANALYTIKER,
            bruker="analytiker",
            begrunnelse="Til kartlegging per postnummer.",
            foreslatte_grupper=[{"ad_gruppe": gruppe, "visningsnavn": forslagsnavn}],
        )
    print(f"{'Til godkjenning' if send else 'Utkast'}: {s['navn']} (id {sid})")


def _avvik(engine: Engine) -> None:
    """Et oppslag på en overvåket nøkkel og to avviste forsøk, gjennom kjøremotoren."""
    with engine.connect() as conn:
        if conn.execute(text("SELECT count(*) FROM avvik")).scalar_one():
            print("Avvik finnes fra før")
            return
        sid = conn.execute(
            text("SELECT id FROM sporring WHERE navn = 'Person fra fødselsnummer'")
        ).scalar_one()
    # Høyst to nøkler per kall: tre nøkler gir et avvist forsøk som har formål, så alle demokjøringer
    # i loggen kan kjennes igjen på «Demo:» i formålet (også de avviste).
    i = Innstillinger(avvik_mange_avviste=2, maks_nokler=2)  # type: ignore[call-arg]  # resten fra miljøet
    varehus = create_engine(os.environ[KOBLING[2]])
    try:
        with varehus.connect() as conn:
            ansatt = conn.execute(
                text("SELECT fnr FROM datasheet.person ORDER BY fnr OFFSET 10 LIMIT 1")
            ).scalar_one()
            andre = list(
                conn.execute(
                    text("SELECT fnr FROM datasheet.person ORDER BY fnr OFFSET 20 LIMIT 2")
                ).scalars()
            )
    finally:
        varehus.dispose()
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO overvaket_nokkel (nokkeltype, nokkel_hash, liste, opprettet_av, nokkel_id) "
                "VALUES ('fnr', :h, :l, :b, :nid) ON CONFLICT DO NOTHING"
            ),
            {
                "h": nokkel_hash(i.logg_nokkel, "fnr", ansatt),
                "l": OVERVAKET_LISTE,
                "b": DATAANSVARLIG,
                "nid": i.logg_nokkel_id,
            },
        )
    koblinger = Koblingslager()
    motor = Kjoremotor(i, engine, koblinger)
    motor.etter_kjoring = Avviksregler(i, engine)
    sb = Bruker(
        bruker_id=SAKSBEHANDLER,
        bruker="saksbehandler",
        navn="Sara Saksbehandler",
        grupper=[saksbehandlergruppe()[0]],
    )
    try:
        motor.kjor(sb, sid, parametre={}, formaal="Demo: sak 2026-118", nokler=[andre[0], ansatt])
        for _ in range(2):
            try:
                motor.kjor(
                    sb,
                    sid,
                    parametre={},
                    formaal="Demo: forsøk med for mange nøkler",
                    nokler=[*andre, ansatt],
                )
            except Avvist:
                pass
    finally:
        koblinger.lukk()
    print("Avvik laget: overvåket nøkkel og mange avviste forsøk")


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
    gruppe, tilgangsnavn, _ = saksbehandlergruppe()
    engine = create_engine(url)
    try:
        with engine.begin() as conn:
            kobling = _kobling(conn)
            demo_modus = os.environ.get("DATASHEET_DEMO_MODUS", "").strip().lower() in ("1", "true", "ja")
            sporr_liste = [*SPORRINGER, *BRANSJE_SPORRINGER] if demo_modus else SPORRINGER
            for s in sporr_liste:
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
                    gruppe,
                    krever_formaal=False if demo_modus else s["krever_formaal"],
                    maks_rader=s["maks_rader"],
                    visningsnavn=tilgangsnavn,
                )
                print(f"Publisert: {s['navn']} (id {sid})")
            _utkast(conn, kobling, UTKAST, send=False)
            _utkast(conn, kobling, TIL_GODKJENNING, send=True)
        _avvik(engine)
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    sys.exit(main())
