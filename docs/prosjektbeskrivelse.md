# Datasheet – prosjektbeskrivelse og byggeplan

Dec 10, 2026 · @Alex · Arbeidsnavn · oppdatert 2026-12-11

## Sammendrag

Datasheet gir saksbehandlere svar fra datavarehuset rett i Excel, uten SQL og uten egen databasetilgang. Analytikere skriver og vedlikeholder godkjente spørringer, dataansvarlige styrer hvem som får kjøre dem, og hver kjøring logges med formål.

Løsningen er selvhostet: den kjører i kundens eget nettverk, og data forlater aldri virksomheten. Tjenesten står i sikker sone ved siden av datavarehuset, og saksbehandleren får svar på laptopen gjennom en godkjent kanal, slik OBI gjør i dag. Den bygger videre på kontoscript, som allerede viser kjernegrepet: marker en kolonne, høyreklikk og få den beriket med data fra databasen.

Målet med første versjon er en pilot hos én kunde, med 10–20 spørringer i bruk av ekte saksbehandlere.

## Status

Per 2026-12-11. Detaljene (valg, avvik, hva som ikke er verifisert) står i `docs/fremdrift.md`; beslutningene i `docs/beslutninger.md` (B1–B24).

- **Ferdige faser:** fase 0 (fundament), fase 1 (spørringsmotor) og fase 3 (admin og styring) er ferdige. Fase 2 (Excel-tillegg) er bygget, testet i ekte Excel på Windows med Keycloak-innlogging i tre runder og merget, men er ikke avsluttet, fordi Port 2 ikke er oppfylt. Alt er slått sammen med `main` og pushet til et privat GitHub-repo, og CI er grønn der.
- **Porter:** Port 1 er oppfylt. Port 2 er **ikke** oppfylt. Port 3 hører til fase 4, som ikke er startet.
- **Det som står i veien for Port 2:** en Entra-tenant med appregistreringer for API og tillegg (så innloggingen kan prøves mot Entra i stedet for Keycloak), og en testbruker som ikke er Alex, som kan løse oppgaven i Excel uten hjelp.
- **Fase 4 er ikke startet.** Revisjonsloggen i perioder med kontrollpunkter (B14, B15) må være på plass før piloten.

## Problem og målgruppe

Saksbehandlere trenger data fra datavarehuset, men har verken tilgang eller kunnskap til å kjøre SQL. De må gå via en analytiker, venter lenge og får ofte aldri svar. Analytikerne bruker samtidig mye tid på enkeltuttrekk.

Microsofts egne verktøy (Power Query) løser ikke dette: de krever at hver bruker har lesetilgang til tabellene, og det er nettopp det dataansvarlig ikke vil gi. I store etater forlater skarpe data dessuten bare sikker sone (VDI) gjennom godkjente kanaler. OBI (Oracle Business Intelligence) er en slik kanal i dag, men gir bare ferdige tabeller filtrert på enkle kriterier som årstall.

| Rolle | Hva de trenger | Hvor de jobber |
| --- | --- | --- |
| Saksbehandler | Berike egne lister (fødselsnr., orgnr., kontonr.) og hente ferdige uttrekk | Excel-tillegget |
| Analytiker | Skrive spørringen én gang og slippe gjentatte forespørsler | Admin-web |
| Dataansvarlig | Kontroll på hvem som ser hva, og et revisjonsspor som tåler kontroll | Styringsflaten |
| IT/drift | Noe som er lett å installere, oppdatere og sikre | Docker/Kubernetes |

Kjøperen er dataansvarlig og IT, ikke saksbehandleren. Første målgruppe er bank og forsikring, deretter etater: der finnes strenge krav til hvem som ser hva, mange saksbehandlere og analytikere som er en flaskehals. Bank og forsikring er en raskere vei inn (antihvitvasking, kundekontroll), og alliansene, som SpareBank 1 og Eika, kan gi mange banker gjennom én avtale. Mindre private bedrifter uten sikker sone er ikke hovedmålgruppen, fordi Power Query og Power BI dekker mye av behovet der.

## Løsning og prinsipper

Fem prinsipper styrer alle designvalg:

1. **Tilgang til spørring, ikke til tabell.** Brukeren får lov til å kjøre en godkjent spørring. API-et kjører den med en egen tjenestekonto som bare kan lese.
2. **Berikelse først.** Saksbehandleren starter fra sin egen liste. Hver spørring erklærer en *nøkkeltype* den tar inn (fødselsnr., orgnr., kontonr.). Når brukeren markerer en kolonne, foreslår tillegget bare berikelser som passer og som brukeren har tilgang til.
3. **Alt logges, med formål.** Hver kjøring får bruker, tidspunkt, spørringsversjon, parametere, formål eller saksnummer og antall rader. Selve resultatdataene lagres ikke.
4. **Fireøyneprinsippet.** Analytikeren skriver, dataansvarlig godkjenner. Publiserte versjoner kan ikke endres; en endring gir en ny versjon.
5. **Selvhostet og stille.** Alt kjører i kundens eget miljø, på egne servere eller i kundens egen Azure-tenant, kan installeres uten internett og kontakter aldri leverandøren. API-et står i sikker sone ved siden av datavarehuset, så databasekoblingen forlater aldri sonen; bare svar på godkjente spørringer går ut, slik som i dagens OBI-kanal.

## Arkitektur

Spørringstjenesten står i sikker sone ved siden av datavarehuset, på samme måte som en OBI-server. Den er eneste vei til datavarehuset.

&#91;embedded content: Datasheet-arkitektur · 3 brukerflater, 1 tjeneste, 2 databaser\]

Excel-tillegget er HTML/JS som lastes fra kundens egen server (`addin-web`) og rulles ut sentralt via Microsoft 365-admin eller en delt nettverksmappe. Det eneste tillegget laster utenfra, er `office.js` fra Microsofts CDN, og det skjer i Excel på laptopen, ikke i sikker sone (B18). Saksbehandlerens PC når API-et bare gjennom en sikker inngang og får bare svar på godkjente spørringer, aldri databasekoblingen. Analytiker og dataansvarlig jobber i sikker sone.

### Arbeidsdeling med kunden

Datasheet leverer API-et i sikker sone, Excel-tillegget, admin og styringsflate, og en godkjenningspakke. Kunden eier og godkjenner åpningen fra laptop gjennom sin sikre inngang til API-et, og hvilke typer data som får gå gjennom den. Hver etat må godkjenne åpningen selv, slik alle slike kanaler fungerer, også OBI.

- **Retning:** laptopen kaller inn gjennom kundens sikre inngang. API-et åpner aldri forbindelser ut av sonen.
- **Eksisterende inngang:** målet er et nytt endepunkt bak inngangen etaten allerede bruker for OBI, eller for BI-verktøyet som erstatter det, ikke en ny tunnel.
- **Hvem bruker hva hvor:** Excel-tillegget brukes fra laptopen. Admin-web og styringsflate brukes fra nettleseren i VDI, slik analytikere bruker Databricks i dag.
- **Tilleggsfilene:** HTML/JS for tillegget inneholder ingen data og kan ligge på en vanlig intern webserver. Bare dataforespørslene går gjennom den godkjente åpningen. Adresser og innlogging for tillegget settes av kunden ved oppstart (B20). Laptopen må kunne nå Microsofts CDN for `office.js`; kunder som stenger den, kan ikke bruke tillegget (B18).

### Drift hos en etat på Azure Databricks

Etter migreringen fra Oracle strekker sikker sone seg inn i etatens private Azure-nett. Databricks kan bare nås fra sikker sone, for eksempel fra nettleseren i VDI, og ikke fra laptopen.

| Driftsform | Hvor den kjører | Passer for |
| --- | --- | --- |
| Container i sikker sone (førstevalg) | Lokalt eller i etatens private Azure-nett (Azure Container Apps eller Kubernetes), med privat forbindelse til Databricks SQL warehouse | Etater og banker |
| Databricks App | Inne i Databricks-arbeidsområdet | Kunder der laptopen kan nå arbeidsområdet. Virker neppe der Databricks er låst til sikker sone |

- **Tilgang i Unity Catalog:** godkjente views legges i et eget skjema (for eksempel `datasheet`), og tjenestekontoen får bare lese det. Dataansvarlig ser der nøyaktig hva Datasheet kan nå.
- **Logg i to lag:** Unity Catalog logger spørringene fra tjenestekontoen, og Datasheet logger hvem som spurte og hvorfor.
- **Én pålogging:** Databricks, Excel og Datasheet bruker alle Entra ID, og etatens regler for betinget tilgang gjelder automatisk.
- **Uten internett i sonen:** API-et må kunne kontrollere Entra-tokens. Bekreft at Microsofts påloggingstjenester er åpnet fra sonen; ellers lastes nøklene inn manuelt. Containerbilder ligger i kundens interne register, og utrulling skjer via kundens egen pipeline (for eksempel GitHub Enterprise).

## Datamodell og API

Metadata ligger i en egen Postgres-database, adskilt fra kundens datavarehus (minst PostgreSQL 16, B11). Ti tabeller dekker MVP-en. De lages av migreringene `0001`–`0005` i `db/migrations/versions/`; `id` er løpenummer i alle tabeller, og `opprettet` er satt av databasen.

| Tabell | Viktigste felter | Merknad |
| --- | --- | --- |
| `sporring` | id, navn, beskrivelse, domene, eier, opprettet | Den stabile identiteten. Navnet endres ikke etter opprettelsen |
| `sporring_versjon` | id, sporring\_id, versjon, sql, kobling\_id, status, inn\_nokkeltype, dataklasse, opprettet\_av, godkjent\_av, godkjent | Status: utkast → til\_godkjenning → publisert → trukket. Låst fra `til_godkjenning`, og ingen kan godkjenne sin egen versjon (B9). Høyst én publisert versjon per spørring. `dataklasse` er fri tekst som må stå på listen i driftsoppsettet (B12). `opprettet_av` og `godkjent_av` er `bruker_id` fra tokenet (B10) |
| `parameter` | id, versjon\_id, navn, type, pakrevd, er\_liste, beskrivelse | Typer: tekst, tall, dato, fnr, orgnr, kontonr. Låst sammen med versjonen |
| `tilgang` | id, sporring\_id, ad\_gruppe, visningsnavn, krever\_formaal, maks\_rader | Tilgang gis til grupper, aldri enkeltpersoner. `ad_gruppe` er gruppens objekt-ID fra tokenet; `visningsnavn` brukes bare i admin-web (B10). Med flere grupper gjelder den høyeste radgrensen, og formål kreves hvis minst én gruppe krever det (B16) |
| `kobling` | id, navn, dialekt, hemmelighet\_ref, opprettet | `hemmelighet_ref` er *navnet* på miljøvariabelen med adressen og tjenestekontoen (må starte med `DATASHEET_KOBLING_`, V32). Passordet ligger aldri i tabellen |
| `kjoring` | id, kjoring\_id (UUID), tid, bruker\_id, bruker, versjon\_id, parametre, formaal, antall\_rader, varighet\_ms, status, grunn, sql\_hash, test, hash\_versjon, forrige\_hash, hash | Revisjonsloggen: bare tillegg, aldri endring (triggere, B9). Alle kjøringer logges, også avviste (`grunn`) og testkjøringer (`test`). `parametre` har de normaliserte nøklene (B14). `hash` er HMAC-SHA256 i en kjede (B15), og `hash_versjon` sier hvilket utvalg av felt hashen dekker. Resultatdata lagres aldri |
| `avvik` | id, kjoring\_id, regel, alvorlighet, bruker\_id, beskrivelse, opprettet, behandlet\_av, behandlet, behandlet\_kommentar | Fylles av avviksreglene ved hver kjøring (B21). Kan bare behandles, én gang, og ikke slettes |
| `godkjenning` | id, versjon\_id, hendelse, bruker\_id, bruker, begrunnelse, foreslatte\_grupper, tid | Hendelsene sendt, trukket\_tilbake, godkjent, avvist og trukket. Bare tillegg (V76) |
| `styringslogg` | id, tid, bruker\_id, bruker, handling, detaljer, antall\_rader, hash\_versjon, forrige\_hash, hash | Hvem som har søkt i, eksportert eller verifisert loggen, behandlet avvik og endret overvåkede nøkler. Egen hash-kjede med samme nøkkel (B23). Bare tillegg |
| `overvaket_nokkel` | id, nokkeltype, nokkel\_hash, liste, opprettet\_av, opprettet | Lister med nøkler (for eksempel ansatte) som gir avvik ved oppslag. Lagres bare som HMAC av den normaliserte nøkkelen (B22) |

API-et kobler til som en egen databasebruker, `datasheet_api`, som ikke eier tabellene. Den har bare `SELECT` og `INSERT` på `kjoring`, `godkjenning` og `styringslogg`, og bare de rettighetene på de andre tabellene som admin trenger (B9). Migreringene kjører med en annen bruker.

**Konvensjon for berikelse.** En berikelsesspørring tar inn listen `:nokler` og må returnere en kolonne `nokkel`. Da kan tillegget koble svaret tilbake til riktig rad. I Postgres brukes `= ANY(:nokler)`; i Databricks brukes `IN (:nokler)`, og API-et deler listen opp i bolker. Gir en nøkkel flere rader, fylles ingen verdier for den, og statuskolonnen sier «N treff – bruk Hent data»; rader settes aldri inn i brukerens ark (B19).

Alle ruter ligger under `/api/v1/` og krever et gyldig token, bortsett fra `helse`. Rollene (`analytiker`, `dataansvarlig`, `styring`) settes av kunden som grupper i oppsettet (`DATASHEET_ANALYTIKER_GRUPPER` og tilsvarende); en rute uten riktig rolle gir 403. Admin-web serveres av API-et under `/admin/` (utenfor `/api/v1/`) når `DATASHEET_ADMIN_MAPPE` er satt.

**Endepunkter for Excel-tillegget og drift** (`api/app/main.py`)

| Metode | Sti | Hva |
| --- | --- | --- |
| GET | `/api/v1/helse` | Svarer når metadatabasen svarer. Krever ikke token |
| GET | `/api/v1/meg` | Hvem tokenet tilhører: `bruker_id`, navn, grupper og roller |
| GET | `/api/v1/openapi.json` | API-beskrivelsen. Swagger UI og ReDoc er slått av (V8) |
| GET | `/api/v1/katalog` | Spørringer brukeren har tilgang til |
| GET | `/api/v1/katalog?nokkeltype=fnr` | Berikelser som passer en markert kolonne (`fnr`, `orgnr` eller `kontonr`) |
| GET | `/api/v1/katalog/{id}` | Én spørring med parameterskjemaet (brukes når en tabell oppdateres). 404 hvis brukeren ikke har tilgang |
| POST | `/api/v1/kjor/{id}` | `{parametre, formaal}` → rader, `kolonnetyper` og `kjoring_id` |
| POST | `/api/v1/berik/{id}` | `{nokler, parametre, formaal}` → rader per nøkkel og ugyldige nøkler med grunn (`parametre` er valgfri) |

**Endepunkter for admin** (`api/app/admin.py`)

| Metode | Sti | Rolle | Hva |
| --- | --- | --- | --- |
| GET | `/api/v1/admin/koblinger` | analytiker eller dataansvarlig | Koblingene en spørring kan bruke (uten hemmelighetsnavn) |
| GET | `/api/v1/admin/sporringer` | analytiker eller dataansvarlig | Alle spørringer med versjonsstatus |
| GET | `/api/v1/admin/sporringer/{id}` | analytiker eller dataansvarlig | Én spørring med versjoner, parametere og tilganger |
| POST | `/api/v1/admin/sporringer` | analytiker | Ny spørring med første utkast |
| PATCH | `/api/v1/admin/sporringer/{id}` | analytiker | Beskrivelse og domene |
| PUT | `/api/v1/admin/versjoner/{id}` | analytiker | Endre et utkast (SQL, parametere, nøkkeltype, dataklasse, kobling) |
| POST | `/api/v1/admin/versjoner/{id}/ny-versjon` | analytiker | Nytt utkast som kopi av siste versjon |
| DELETE | `/api/v1/admin/versjoner/{id}` | analytiker | Slett et utkast |
| POST | `/api/v1/admin/versjoner/{id}/test` | analytiker eller dataansvarlig | Testkjøring med lav radgrense (logges som test) |
| POST | `/api/v1/admin/versjoner/{id}/send` | analytiker | Send til godkjenning, med foreslåtte grupper |
| POST | `/api/v1/admin/versjoner/{id}/trekk-tilbake` | analytiker | Trekk en versjon tilbake fra godkjenning |
| POST | `/api/v1/admin/versjoner/{id}/godkjenn` | dataansvarlig | Godkjenn og publiser (ikke egen versjon) |
| POST | `/api/v1/admin/versjoner/{id}/avvis` | dataansvarlig | Avvis med begrunnelse |
| POST | `/api/v1/admin/versjoner/{id}/trekk` | dataansvarlig | Trekk en publisert versjon, med begrunnelse |
| PUT | `/api/v1/admin/sporringer/{id}/tilganger` | dataansvarlig | Gruppe, formålskrav og radgrense |
| DELETE | `/api/v1/admin/sporringer/{id}/tilganger/{ad_gruppe}` | dataansvarlig | Fjern en gruppes tilgang |

**Endepunkter for styring** (`api/app/styring.py`). Hvert søk, hver eksport og hver verifisering logges i styringsloggen før svaret gis (B23).

| Metode | Sti | Rolle | Hva |
| --- | --- | --- | --- |
| GET | `/api/v1/styring/logg` | styring | Søk på bruker, spørring, periode, status, nøkkel, test og `kjoring_id` |
| GET | `/api/v1/styring/logg.csv` | styring | Samme søk som CSV for Excel |
| GET | `/api/v1/styring/logg/verifiser` | styring | Sjekker at hash-kjedene i revisjonsloggen og styringsloggen er hele |
| GET | `/api/v1/styring/statistikk` | styring | Bruk per spørring, bruker og uke |
| GET | `/api/v1/styring/avvik` | styring eller dataansvarlig | Avvikslisten (standard: ubehandlede) |
| POST | `/api/v1/styring/avvik/{id}/behandlet` | dataansvarlig | Marker et avvik som behandlet, med kommentar |
| GET | `/api/v1/styring/overvakede-nokler` | dataansvarlig | Listene med overvåkede nøkler og antall |
| POST | `/api/v1/styring/overvakede-nokler` | dataansvarlig | Legg nøkler til en liste |
| DELETE | `/api/v1/styring/overvakede-nokler/{liste}` | dataansvarlig | Slett en liste |
| GET | `/api/v1/styring/styringslogg` | styring | Hvem som har søkt i, eksportert og verifisert loggen |

## Sikkerhet og personvern

Sikkerheten er det kunden kjøper, så den bygges inn fra fase 1, ikke til slutt.

- **SQL:** bare én `SELECT`/`WITH`-setning per spørring, kontrollert med en SQL-parser ved lagring, ved publisering og ved hver kjøring. Parametere bindes alltid og limes aldri inn i teksten.
- **Databasetilgang:** tjenestekontoen har bare lesetilgang, helst bare til views. I Databricks er dette en service principal med SELECT på godkjente views i Unity Catalog, som API-et logger inn med via OAuth M2M (B17). Én konto per datadomene gir mindre skade om én lekker.
- **Grenser:** tidsavbrudd per kjøring, radgrense per tilgang, en grense for antall kjøringer per bruker per time og en egen grense for avviste forsøk, så loggen ikke kan fylles.
- **Pålogging:** Entra ID (Microsoft 365) med kundens MFA, for eksempel Microsoft Authenticator. Tillegget bruker single sign-on, så brukeren slipper å logge inn på nytt. Ingen egen brukerdatabase. Identiteten er den stabile `bruker_id` fra tokenet (`oid` i Entra), og gruppene kommer fra tokenet; for mange grupper avvises kallet, aldri behandlet som en tom liste (B10).
- **Rettigheter på radnivå:** brukerens stabile ID sendes som en skjult parameter (`:bruker`), så analytikeren kan begrense hva spørringen returnerer. Parameteren `:bruker_enhet` er ikke laget.
- **Revisjonslogg:** bare tillegg, håndhevet av triggere i databasen og av en databasebruker uten eierrettigheter (B9). Hash-kjeden er HMAC-SHA256 med nøkkel fra kundens hemmelighetslager (B15). Resultatdata lagres ikke (dataminimering). Nøkler i en berikelse lagres normalisert i loggen (B14), så loggen er et register med personopplysninger og krever lagringstid og sletting av hele perioder (fase 4). Styring av loggen har en egen hash-kjede (B23).
- **Avviksregler (enkle i MVP):** mange oppslag på kort tid, mange avviste forsøk, oppslag utenfor arbeidstid og oppslag på nøkler fra lister kunden selv legger inn (for eksempel ansatte), lagret bare som HMAC (B22). Reglene kjøres i API-et rett etter hver kjøring (B21).
- **Kundens personvernvurdering (DPIA):** lever en ferdig beskrivelse av dataflyt, lagring og logging som kunden kan bruke i sin egen vurdering.

**Klassifisering per spørring.** Hver spørringsversjon har en dataklasse, som dataansvarlig ser og godkjenner sammen med SQL-en. Kundens godkjenning av kanalen gjelder bestemte dataklasser. Hvilke klasser som er godkjent, settes av kundens drift i oppsettet (`DATASHEET_TILLATTE_DATAKLASSER`), ikke i admin-web, og Datasheet avviser kjøring og publisering av versjoner utenfor listen (B7, B12).

## Teknologivalg og repostruktur

Stacken holdes lik kontoscript der det går, så mest mulig kan gjenbrukes.

| Del | Valg | Hvorfor |
| --- | --- | --- |
| API | Python, FastAPI | Samme som kontoscript |
| Databasekoblinger | SQLAlchemy Core + drivere per dialekt | PostgreSQL først (utvikling og demo), deretter Azure Databricks; kobling tre velges av første pilotkunde. Én kodevei for alle |
| SQL-kontroll | sqlglot | Parser og sjekker SQL på tvers av dialekter |
| Metadata | PostgreSQL + Alembic-migreringer | Samme som kontoscript |
| Excel-tillegg | Office.js, TypeScript, Vite | Fungerer i Excel på PC, Mac og nett. Gjenbruker JS fra kontoscript |
| Admin-web | TypeScript, Vite, CodeMirror 6 for SQL, uten rammeverk | Samme verktøy og samme pålogging som tillegget; få avhengigheter (V56, V87). Serveres av API-bildet under `/admin/` (B5) |
| Pålogging i utvikling | Keycloak i docker compose | Står i for Entra ID lokalt; test også mot en ekte Entra-tenant |
| Leveranse | Docker-bilder, docker compose, Helm-chart i fase 4 | Enkelt for utvikling, Kubernetes hos piloten |
| Test | pytest, Vitest, Playwright | API-, enhets- og grensesnittester |

**Gjenbruk fra kontoscript:** `norsk.py` (MOD11 og normalisering av kontonumre) blir grunnlaget for nøkkeltypene. Den syntetiske generatoren blir et demo-datavarehus. Høyreklikk-logikken fra regnearket blir berikelsesflyten i tillegget.

```
datasheet/
  api/app/
    main.py            oppstart og ruter for tillegget (`/api/v1/`)
    admin.py           ruter for admin (utkast, godkjenning, tilgang)
    styring.py         ruter for styring (logg, statistikk, avvik)
    adminweb.py        serverer admin-web under `/admin/`, med CSP
    config.py          oppsett fra miljøvariabler
    palogging.py       tokenkontroll (OIDC) og nøkkelsett
    roller.py          roller fra grupper
    katalog.py         spørringer, versjoner, parametere, godkjenning
    sqlkontroll.py     SQL-kontroll med sqlglot
    kjoring.py         validering, binding, grenser, utføring
    tilgang.py         grupper, formålskrav
    logg.py            revisjonslogg med hash-kjede
    styringslogg.py    styringsloggen med egen hash-kjede
    avvik.py           avviksregler, kjøres etter hver kjøring
    nokkeltyper.py     fnr, orgnr, kontonr (fra norsk.py)
    koblinger/         én modul per databasedialekt (postgres, databricks)
    lisens.py          signert lisensfil, sjekkes lokalt (fase 4, ikke laget)
  addin/               Office.js-tillegg, addin-web og manifest
  admin/               admin-web og styringsflate
  db/migrations/       Alembic
  demo/varehus/        syntetisk datavarehus (fra kontoscript)
  deploy/              docker-compose.yml, keycloak, senere helm/
  docs/
```

## Byggeplan

Fem byggefaser gir en pilotklar versjon etter omtrent 11–15 uker med fokusert arbeid; deretter følger en pilot på 6–8 uker. Tre porter avgjør om neste fase kan starte. Ukene er et grovt anslag for én utvikler og blir lengre på deltid.

&#91;embedded content: Byggeplan · 6 faser, 3 porter\]

### Fase 0 – Fundament (1–2 uker)

- [x] Nytt repo med strukturen over, docker compose med API, metadata-Postgres, demo-varehus, Keycloak og addin-web
- [x] Demo-varehus fylt med syntetiske data fra kontoscript-generatoren (lastet med `COPY`, ikke `til_sql()`; V13)
- [x] Metadataskjema med Alembic-migreringer
- [x] CI som kjører tester og bygger Docker-bilder. Grønn på GitHub (pytest mot Postgres 16 og 17, tillegget, admin-web, røyktest og Playwright, bygging av bildene; V22, V106–V108). Signering, SBOM og oppgraderingstest er plassholdere til fase 4

Port 0 (ferdig når): `docker compose up` gir et kjørende miljø med testbrukere. **Oppfylt.**

### Fase 1 – Spørringsmotor (2–3 uker)

- [x] Katalog med spørringer, versjoner og typede parametere
- [x] SQL-kontroll med sqlglot (bare én SELECT)
- [x] Utføring med bundne parametere, tidsavbrudd og radgrense
- [ ] Koblinger for PostgreSQL (utvikling og demo) og deretter Azure Databricks SQL warehouse. PostgreSQL er ferdig. Databricks har bare enhetstester (ingen test-arbeidsområde ennå) og bruker token i adressen; OAuth M2M kreves før et ekte arbeidsområde (B17, se fase 4)
- [x] Berikelse med `:nokler` og bolkvis oppdeling (V31)
- [x] Nøkkeltyper med validering (fnr, orgnr, kontonr)
- [x] Tilgangssjekk på grupper fra påloggingstoken (B10, B16)
- [x] Revisjonslogg med hash-kjede og verifisering (HMAC, B15)

Port 1: en publisert spørring kjøres trygt via API-et og logges. Tester viser at SQL-injeksjon og ulovlige setninger avvises. **Oppfylt.**

### Fase 2 – Excel-tillegg (3–4 uker)

- [x] Office.js-prosjekt med manifest, HTTPS i utvikling og sideloading (prøvd i Excel på Windows)
- [ ] Pålogging med Entra ID single sign-on (Keycloak bare lokalt). Keycloak virker i Excel; Entra (NAA) er bare testet med falske svar og er aldri prøvd mot en ekte tenant (V68)
- [x] Panel «Hent data»: katalog, parameterskjema, resultat som Excel-tabell
- [x] «Berik kolonne» i høyreklikkmenyen, med gjenkjenning av nøkkeltype. Høyreklikk gjorde først ingenting i Excel; rettet (V94) og bekreftet i Excel, også for orgnr og med husket valg av berikelse (V118)
- [x] Formålsfelt som huskes per økt (V65, V95, V111)
- [x] Oppdatering av en hentet tabell (V64, V73, V97)

Port 2: en testbruker uten SQL-kunnskap beriker en liste med fødselsnumre på under ett minutt uten hjelp. **Ikke oppfylt:** krever en testbruker som ikke er Alex, i ekte Excel, med pålogging gjennom Entra.

### Fase 3 – Admin og styring (3 uker)

- [x] SQL-redigering med testkjøring og forhåndsvisning
- [x] Parameter- og nøkkeltypeoppsett
- [x] Godkjenningsflyt: send, godkjenn, avvis, trekk tilbake
- [x] Tilgangsstyring på grupper
- [x] Logg med søk, filter og CSV-eksport
- [x] Enkel statistikk og avviksliste (avvik beregnes ved hver kjøring, B21)

Fase 3 har ingen egen port; den er avsluttet med en porttest (Playwright) av hele flyten fra analytiker til logg.

### Fase 4 – Sikkerhet og leveranse (2–3 uker)

- [ ] Entra ID med single sign-on, testet med MFA og i VDI
- [ ] OAuth M2M med service principal for Databricks (B17), før noen kobler til et ekte arbeidsområde. Et personlig token er bare for utvikling mot test-arbeidsområdet
- [ ] Hemmeligheter fra miljø eller hemmelighetslager. Fra miljøvariabler er gjort (V5, V32); støtte for et hemmelighetslager (for eksempel Key Vault) gjenstår
- [ ] Alle GitHub Actions låst til commit-SHA og alle basisbilder til digest, med Dependabot eller Renovate (B13)
- [ ] Revisjonsloggen i perioder med avsluttende kontrollpunkt, lagringstid satt av kunden og sletting av hele perioder som ikke bryter kjeden (B14). Må være på plass før piloten
- [ ] Bytte av HMAC-nøkkelen til revisjonsloggen (B15), for eksempel ved overgang til en ny periode (B14), uten at eldre perioder slutter å kunne verifiseres. Rutinen må også si at listene med overvåkede nøkler må leses inn på nytt (B22)
- [ ] Kontrollpunkter (antall rader og siste hash) jevnlig til kundens logginnsamling i sikker sone (B15), sammen med periodene. Ikke gjort i fase 3. De må dekke både revisjonsloggen og styringsloggen (B23), og verifiseringsteksten i admin-web må byttes når de finnes (V104)
- [ ] Signert lisensfil, sjekket lokalt
- [ ] Helm-chart for Kubernetes (AKS, OpenShift e.l.); Azure Container Apps som alternativ
- [ ] Installasjonspakke for miljøer uten internett (containerbilder til internt register, utrulling via kundens pipeline). Installasjonsveiledningen må si at laptopen må nå Microsofts CDN for `office.js` (B18), og at adresser og innlogging for tillegget settes ved oppstart (B20)
- [ ] Utgivelse: signerte bilder, SBOM, GitHub Release med endringslogg og oppgraderingstest fra forrige versjon (B6)
- [ ] Godkjenningspakke: arkitektur og dataflyt, trusselmodell, maler for ROS og DPIA, liste over programvareavhengigheter (SBOM) og driftsdokumentasjon. DPIA-malen må beskrive at arbeidsboken bærer opplysninger om oppslaget: merknaden på overskriftene viser brukerens navn i Office, formål, parametere og kjørings-ID, og følger filen når den deles (se fase 4 i `docs/fremdrift.md`)
- [ ] Sikkerhetsgjennomgang og ekstern pentest hvis budsjettet tillater det

Port 3: løsningen installeres fra bunnen i et lukket testmiljø etter dokumentasjonen alene.

### Fase 5 – Pilot (6–8 uker)

- [ ] Én avdeling, 10–20 saksbehandlere, 10–20 spørringer laget sammen med analytikerne
- [ ] Ukentlig oppfølging og måling: ventetid før og etter, antall kjøringer, færre forespørsler til analytikerne

## Utenfor MVP

Dette venter til etter piloten, slik at første versjon blir ferdig:

- Skriving tilbake til databasen fra Excel
- Spørringer formulert med naturlig språk (KI som foreslår SQL til analytikeren)
- Planlagte kjøringer og utsending av rapporter
- Egne Excel-funksjoner som `=DATASHEET.HENT(...)`
- Avansert avviksdeteksjon utover enkle regler
- Høy tilgjengelighet og klynging; Databricks App som alternativ driftsform
- Flere språk i grensesnittet
- Sertifiseringer som ISO 27001

## Risikoer, avklaringer og åpne spørsmål

| Risiko | Konsekvens | Tiltak |
| --- | --- | --- |
| Kunden godkjenner ikke åpningen fra laptop til API-et | Saksbehandlere må fortsatt bruke VDI | Godkjenningspakke; nytt endepunkt bak eksisterende OBI-inngang; intern støttespiller som eier behovet |
| Ingen pilotkunde | Produktet bygges uten ekte behov | Snakk med 3–5 saksbehandlere og én dataansvarlig før fase 2 |
| Kunden kjører gammel Excel | Tillegget eller høyreklikkmenyen virker ikke | Avklar Excel-versjon tidlig; ha panelet som reserve for høyreklikk |
| Leverandørrisiko (liten aktør) | Kunden tør ikke kjøpe | Deponering av kildekode og en driftspartner |
| Microsoft eller Databricks tetter gapet | Svakere salgsargument | Hold fokus på berikelse, norske nøkkeltyper, sikker sone og revisjonslogg |
| Treg offentlig anskaffelse | Lang tid uten inntekt | Pilot under terskelverdien; banker som parallell og raskere vei inn |

Avklart:

- **Sikker sone:** OBI brukes i dag utenfor sikker VDI, så det finnes allerede en godkjent kanal for data fra varehuset til saksbehandlere. Datasheet bruker samme mønster: API-et står i sikker sone, og bare svar går ut. Berikelse gir i tillegg *mindre* data ut enn OBI, fordi brukeren bare får radene for nøklene i egen sak.
- **Målgruppe:** bank og forsikring først (gjerne via alliansene), deretter etater. Mindre private bedrifter uten sikker sone er ikke hovedmålgruppen.
- **Database:** PostgreSQL er første kobling (utvikling, test og demo), Azure Databricks (SQL warehouse og Unity Catalog) den første ekte plattformen. Kobling nummer tre velges av første pilotkunde (sannsynligvis Oracle, SQL Server eller Snowflake).
- **Drift med Databricks:** Databricks kan bare nås fra sikker sone, så Datasheet kjører som container i sikker sone, lokalt eller i etatens private Azure-nett. Databricks App er et alternativ bare for kunder uten så strenge krav.
- **Pålogging:** Entra ID (Microsoft 365) med kundens MFA. AD FS vurderes bare hvis en kunde krever det.
- **Forretningsmodell:** kommersiell lisens, ikke open core.

Åpne spørsmål:

- Hvem godkjente OBI-kanalen, og hva kreves for å få godkjent et nytt endepunkt av samme type?
- Hva erstatter OBI etter Oracle, og hvem jobber med det? Er Datasheet med i den samtalen, kan det godkjennes sammen med resten.
- Hvem i etaten kan være intern støttespiller og eie behovet?
- Er Microsofts påloggingstjenester (Entra) åpnet fra sikker sone, slik at API-et kan kontrollere tokens?
- Hvis du er ansatt i målkunden: hva sier arbeidsavtalen om bierverv og rettigheter til ideer?
- Er navnet Datasheet ledig som domene og varemerke? Et vanlig ord kan være vanskelig å registrere.
- Hvordan skiller Datasheet seg fra Databricks' eget Excel-tillegg hos Databricks-kunder? Det tillegget krever at brukeren selv har lesetilgang i Unity Catalog; Datasheet gjør ikke det.

## Neste steg

- [ ] Sjekk arbeidsavtalen og navnet Datasheet
- [ ] Finn ut hvem som godkjente OBI-kanalen, og hvem som jobber med erstatningen etter Oracle
- [ ] Book samtaler med 3–5 saksbehandlere og én dataansvarlig; spør hvilke tre spørsmål de oftest venter på svar på
- [x] Opprett repoet og start fase 0
- [ ] Skriv de tre første demospørringene mot demo-varehuset ut fra svarene. Demospørringer finnes (fem publiserte, `demosporringer` i compose, V40 og V116), men er skrevet uten samtalene over; punktet står åpent til de er gjort sammen med saksbehandlere
