# Datasheet

> **Prøv live nå (0 oppsett, ingen innlogging):**
> ### 👉 [Åpne Datasheet – Interaktiv demo](https://datasheet-demo.onrender.com/demo/)
>
> *Demoen kjører gratis på Render + Neon med 100 % syntetiske data og støtter både **Norsk (`NO`)** og **Engelsk (`EN`)**. Første besøk etter en pause kan ta 30–50 sekunder mens serveren våkner.*

---

![Datasheet landingsside](docs/bilder/landing.png)

## Hva er Datasheet?

**Datasheet** er et selvhostet Excel-tillegg, API-gateway og styringsgrensesnitt som lar saksbehandlere hente godkjente oppslagsdata fra datavarehuset rett inn i Excel — **uten SQL, uten databasetilgang og med fullt revisjonsspor**.

I stedet for at ansatte kopierer filer, sender e-poster til IT eller får direkte lesetilgang til følsomme tabeller, gir Datasheet en kontrollert bro mellom regnearket og datavarehuset:

- **Saksbehandler** markerer celler i Excel (f.eks. kontonumre, registreringsnumre, fødselsnumre, kundenumre eller varenumre), velger hvilke felt som trengs, og klikker **Berik**.
- **Analytiker** utforsker skjemaer og kolonner, tester SQL-spørringer i et Snowflake-inspirert arbeidsark, og sender ferdige spørringsutkast til godkjenning.
- **Admin / Dataansvarlig** godkjenner spørringer etter **fireøyneprinsippet**, styrer gruppetilganger og radgrenser, overvåker nøkler, behandler avvik og verifiserer den kryptografiske hash-kjeden i revisjonsloggen.

---

## De tre rollene i systemet

### 1. Saksbehandler — Berikelse rett i regnearket
Saksbehandler ser kun regnearket og berikelsesmenyen — ingen SQL, ingen tabellnavn og ingen teknisk konfigurasjon.

- Velg nøkkeltype (`kontonr`, `fnr`, `regnr`, `kundenr`, `varenr`, `orgnr`) og huk av nøyaktig hvilke kolonner du vil hente.
- Støtter både enkel celle, markert kolonne (dra-markering) og delvis berikelse av enkeltceller uten å overskrive eksisterende kolonner.
- Høyreklikk → **Berik** eller bruk knappen i sidepanelet.
- I produksjon kjører dette som et ekte **Microsoft Excel-tillegg (Office.js)** med Microsoft Entra ID-pålogging. I demoen kjører det i et innebygd nettleser-regneark med 5 tverrkoblede eksempelark.

![Saksbehandler-visning med beriket regneark](docs/bilder/saksbehandler.png)

---

### 2. Analytiker — Snowflake-inspirert databaseutforsker & SQL-arbeidsark
Analytikeren får et rent to-panels arbeidsmiljø for å utforske datakilder og bygge nye API-spørringer:

- **Objektutforsker til venstre:** Bla gjennom koblinger, skjemaer (`bank_kreditt`, `bilverksted`, `nettbutikk`, `offentlig`, `datasheet`), tabeller, visninger og kolonner med datatyper.
- **Syntetisk forhåndsvisning:** Forhåndsviser tabellstrukturen med syntetiske eksempelverdier generert fra metadata — uten å lese ekte personopplysninger.
- **Live SQL-arbeidsark:** Skriv og kjør `SELECT`-spørringer med `Ctrl+Enter`, kontrollert av `sqlglot` (kun lesing, blokkerer DDL/DML og ikke-tillatte funksjoner; tabelltilgang håndheves av minste-privilegium databaserettigheter på tjenestekontoen).
- **Ett klikk til API-spørring:** Ta en ferdig testet SQL-spørring rett over som et nytt spørringsutkast og send det til godkjenning.

![Analytiker-visning med Snowflake-inspirert databaseutforsker](docs/bilder/analytiker-databaser.png)

---

### 3. Admin / Dataansvarlig — Statuskurver, godkjenning og revisjonslogg
Admin og dataansvarlig har full kontroll over livssyklusen til spørringer, tilganger og etterlevelse:

- **Spørringer gruppert i statuskurver:** Tydelig skille mellom **Kjører live**, **Til godkjenning** og **Utkast**, med søk, domene-filter og antall tilgangsgrupper per spørring.
- **Fireøyneprinsippet:** Analytiker kan aldri godkjenne egen spørring — dataansvarlig inspiserer SQL, testkjøring og foreslåtte grupper før publisering.
- **Revisjonslogg og styringslogg:** Uforanderlig, HMAC-hash-kjedet logg i kalendermåneder med nøkkelrotasjon, eksport til CSV og kryptografisk verifisering (ingen svardata lagres i loggen).
- **Avvik og overvåkede nøkler:** Automatiske regler for mange oppslag, oppslag utenfor arbeidstid, mange avviste forsøk og oppslag på overvåkede nøkler (lagret kun som HMAC).
- **Bruksstatistikk:** KPI-oversikt og fordelinger per spørring, bruker og uke.

![Admin-visning med spørringer gruppert i statuskurver](docs/bilder/admin-sporringer.png)

---

## Arkitektur og sikkerhet

API-et kjører selvhostet i kundens egen sikre sone ved siden av datavarehuset. Databaselegitimasjon forlater aldri sonen.

```mermaid
flowchart LR
    Excel["Excel-tillegg / Nettleser\n(Sender kun nøkler + formål)"]
    API["Datasheet API\n(Entra ID / OIDC · sqlglot · Hash-kjedet logg)"]
    Meta[("Metadatabase\n(Postgres 16/17\nSpørringer · Tilganger · Logg)")]
    DW[("Datavarehus\n(Kun lesing · Postgres / Databricks)")]

    Excel -- "HTTPS + Bearer JWT" --> API
    API -- "Katalog, regler & revisjonsspor" --> Meta
    API -- "Validert SELECT (read-only)" --> DW
```

### Sentrale sikkerhetsprinsipper
- **Tilgang til spørring, ikke tabell:** Saksbehandler kan kun kjøre forhåndsgodkjente spørringer med faste radgrenser og eventuelt formålskrav.
- **Streng SQL-validering (`sqlglot`):** Alle spørringer parses til AST og begrenses til trygg `SELECT` mot tillatte skjemaer/visninger.
- **Manipulasjonssikker revisjonslogg:** Både kjøringslogg og styringslogg er hash-kjedet med HMAC, delt i månedlige perioder med nøkkelring (`key_id`), eksterne JSON-kontrollpunkter til `stdout` og sikker sletting av utløpte perioder (blokkert dersom ubehandlede avvik finnes).
- **Skille mellom demo og produksjon:** Produksjonsbildet (`api/Dockerfile`) inneholder aldri demo-landingssiden, nettleser-regnearket eller stateløs demo-pålogging, og API-et nekter å starte dersom `demo_modus=True` kombineres med Entra ID.

---

## Bransjedatabaser i demoen

Demoen leveres med fire syntetiske bransjeskjemaer som også er **tverrkoblet** slik at du kan følge spor på tvers av spørringer (f.eks. finn eier og disponent for et kontonummer → slå opp personen for å finne sivilstatus og familierelasjoner):

| Bransje (skjema) | Nøkkeltyper | Eksempeldata |
|---|---|---|
| **Bank og kreditt** (`bank_kreditt`) | `kontonr`, `fnr`, `orgnr` | Kontoeier, disponent, bank, kontotype, kredittengasjement og 90-dagers transaksjonsoppsummering |
| **Offentlig / AML** (`offentlig`) | `fnr`, `orgnr`, `kontonr` | Personprofil, adresse, sivilstatus, familierelasjoner (ektefelle, barn, foreldre, søsken) og roller |
| **Bilverksted** (`bilverksted`) | `regnr` | Kjøretøy, merke, modell, EU-frist, kilometerstand, eier (koblet til `fnr`), verkstedordre |
| **Nettbutikk** (`nettbutikk`) | `kundenr`, `varenr` | Kundesegment, lojalitetsnivå, ordrehistorikk, lagerstatus, leverandør og returer |

---

## Kom i gang lokalt

### 1. Kjør hele demoen lokalt med Docker (anbefalt)
Ingen Keycloak, ingen Microsoft-konto og ingen Excel-lisens kreves:

```bash
docker compose -p datasheet-demo -f deploy/docker-compose.yml -f deploy/demo.yml up -d --build --wait
```

Åpne deretter:
- **Landingsside:** http://localhost:8000/demo/
- **Saksbehandler:** http://localhost:8000/demo/ark/nettleser.html?demo_rolle=saksbehandler
- **Analytiker:** http://localhost:8000/admin/?demo_rolle=analytiker#/databaser
- **Admin:** http://localhost:8000/admin/?demo_rolle=admin#/sporringer

### 2. Kjør lokal utviklingsstack med Keycloak / Entra ID
Se [deploy/README.md](deploy/README.md) for komplett oppsett med Keycloak, Microsoft Entra ID og Excel-tillegg (`addin/`).

### 3. Deploy din egen gratis offentlige demo (Render + Neon)
Repoet inkluderer `render.yaml`, `deploy/Dockerfile.demo` og automatisk databaseinitialisering (`deploy/demo_init.py`). Se steg-for-steg-guiden i [deploy/RENDER_NEON.md](deploy/RENDER_NEON.md).

---

## Prosjektstruktur

```text
datasheet/
├── api/                 # FastAPI-backend, SQL-validering, Entra/OIDC, hash-kjedet logg & tester
├── addin/               # Excel-tillegg (Office.js / TypeScript) + nettleser-regneark for demo
├── admin/               # Admin- og analytiker-web (Snowflake-utforsker, spørringer, styring)
├── db/migrations/       # Alembic-migreringer (Postgres 16/17)
├── demo/                # Demo-landingsside, syntetisk datagenerator, bransjeskjemaer & spørringer
├── deploy/              # Docker Compose, Dockerfile.demo, Render/Neon-init og driftsguider
├── docs/                # Arkitekturbeslutninger, fremdrift og skjermbilder
└── render.yaml          # 1-klikks Render Blueprint for gratis demo-hosting
```

---

## Lisens

Dette prosjektet er lisensiert under **PolyForm Noncommercial License 1.0.0** — se [LICENSE](LICENSE).

- **Ikke-kommersiell bruk og evaluering** er tillatt i henhold til lisensen.
- **All kommersiell bruk** (inkludert intern bruk i virksomheter og kommersiell drift) krever skriftlig kommersiell lisens fra rettighetshaver.
