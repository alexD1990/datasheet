# Fremdrift

Oppdateres underveis i hver fase: plan før koding, hak av etter hvert steg, avvik og oppsummering til slutt. Sjekklistene og portene står i `docs/prosjektbeskrivelse.md`.

## Fase 0 – Fundament

Status: ferdig, venter på gjennomgang av Alex (branch `fase-0-fundament`, ikke pushet eller merget)

Første steg i fasen:
- [x] `git init`, `.gitignore` (inkludert `.env`), og flytt `Datasheet – prosjektbeskrivelse og byggeplan.md` til `docs/prosjektbeskrivelse.md` med `git mv` etter første commit
- [x] Bygg-pipeline i GitHub Actions som kjører tester og lager versjonerte containerbilder (signering og SBOM kan komme i fase 4, men strukturen legges nå)

### Plan

Bilder låses til faste versjoner: `postgres:17.7-alpine`, `quay.io/keycloak/keycloak:26.4.7`, `python:3.12.12-slim`, `nginxinc/nginx-unprivileged:1.28.2-alpine3.23`.

- [x] Rydd prosjektbeskrivelsen så den stemmer med B1–B8
- [x] Repostruktur med README i mapper som fylles senere
- [x] API-skjelett: FastAPI, `pyproject.toml`, ruff, pytest, oppsett fra miljøvariabler, `.env.example`
- [x] `GET /api/v1/helse` (metadatabasen svarer)
- [x] `GET /api/v1/meg` med tokenkontroll mot Keycloak; nøkkelsett mellomlagres og kan leses fra fil (B3)
- [x] Metadataskjema i Alembic: sju tabeller, `dataklasse`, `kjoring_id` (UUID), hash-felter, trigger som avviser UPDATE/DELETE på `kjoring`, migrering opp og ned
- [x] Demo-varehus: eget Postgres-bilde, generator og `norsk.py` fra kontoscript, views i skjema `datasheet`, lesebruker
- [x] Keycloak med realm som importeres ved oppstart, tre testbrukere i hver sin gruppe, grupper i tokenet
- [x] `addin-web` med statisk plassholderside
- [x] `deploy/docker-compose.yml` med helsesjekker; migreringsjobb før API-et
- [x] Tester: API, migreringer, uforanderlig logg, lesebrukerens rettigheter, Databricks-tester som hoppes over
- [x] CI i `.github/workflows/` med plassholdere for signering, SBOM og oppgraderingstest
- [x] Røyktest `deploy/roykttest.sh`
- [x] Kjør porten: `docker compose up`, røyktest, `ruff`, `pytest`

### Valg tatt underveis

- V1 – Docker: startet Docker Desktop fra WSL da motoren var av. Alternativer: hoppe over alt som trenger Docker, Podman. Hvorfor: Docker Desktop var installert, bare ikke startet. Bør bli beslutning: nei
- V2 – Postgres-versjon: valgte `postgres:17.7-alpine` for både metadata og varehus. Alternativer: 16 (som kontoscript), 18.1. Hvorfor: 17 finnes hos alle store administrerte Postgres-tjenester (B5 sier helst kundens administrerte Postgres); 18 er for ny. Bør bli beslutning: ja (B11)
- V3 – Python-avhengigheter: valgte uv med `api/uv.lock`, og `api/requirements.lock` med hasher (eksportert fra låsen) i bildet. Alternativer: pip-tools, Poetry. Hvorfor: rask, låser alt, bildet trenger ikke uv. Bør bli beslutning: nei
- V4 – Ruff: én felles `ruff.toml` i roten for all Python. Alternativer: oppsett i `api/pyproject.toml`. Hvorfor: migreringene i `db/` og varehuset i `demo/` skal lintes med samme regler. Bør bli beslutning: nei
- V5 – Oppsett: miljøvariabler med prefikset `DATASHEET_`, lest med pydantic-settings; `.env` lastes aldri automatisk. Alternativer: lese `.env` automatisk. Hvorfor: samme oppførsel i container og lokalt, ingen hemmeligheter som dukker opp av seg selv. Bør bli beslutning: nei
- V6 – Tokenkontroll: bare RS256; krever `exp`, `iat`, `iss`, `aud`, `sub`; 30 s slingring; grupper fra `groups`, bruker fra `preferred_username`. Alternativer: også ES256/PS256, bruker fra `upn`/`oid`. Hvorfor: Entra og Keycloak signerer med RS256; færrest mulige algoritmer. Bør bli beslutning: ja (B10)
- V7 – Nøkkelsett (B3): fil går foran URL når begge er satt. Fra URL mellomlagres det i 1 time, ukjent nøkkel-ID gir ny henting høyst hvert 30. sekund, og forrige nøkkelsett brukes videre når identitetsleverandøren er nede. Filen leses på nytt når den endres. Alternativer: filen som reserve når URL feiler. Hvorfor: enkel regel for driften; manuelt innlastede nøkler skal ikke overstyres i det stille. Bør bli beslutning: nei (detalj under B3)
- V8 – Swagger UI og ReDoc er slått av; `openapi.json` ligger under `/api/v1/`. Alternativer: servere Swagger-filene selv. Hvorfor: begge henter JavaScript fra CDN, som bryter regelen om ingen eksterne ressurser. Bør bli beslutning: nei
- V9 – Publiserte versjoner låses i databasen allerede nå: trigger på `sporring_versjon` (bare `publisert` → `trukket` er lov, ingen sletting) og på `parameter`. Alternativer: vente til fase 1, bare sjekke i API-et. Hvorfor: ufravikelig regel, billig å gjøre i første migrering. Bør bli beslutning: ja (B9)
- V10 – `kjoring`: løpenummer (`bigint`) for rekkefølgen i kjeden pluss `kjoring_id` (UUID); `forrige_hash` og `hash` er `CHAR(64)` heksadesimal SHA-256 og påkrevd; første rad har `forrige_hash` = 64 nuller; `hash` er unik; også TRUNCATE avvises. Alternativer: tomme hash-felter til fase 1. Hvorfor: ingen rader finnes ennå, så det er enklest å stramme inn nå. Bør bli beslutning: ja (form på kjeden, fase 1)
- V11 – Avgrensninger i skjemaet: `kjoring.status` ∈ {ok, feil, avvist, tidsavbrudd}; høyst én publisert versjon per spørring; publisert krever `godkjent_av`; parameternavn `^[a-z][a-z0-9_]*$`; `tilgang.maks_rader` 1000 som standard; `kjoring.formaal` kan være tom (testkjøringer og avviste kjøringer). Alternativer: færre avgrensninger. Hvorfor: databasen fanger feil tidlig; alt kan endres med en ny migrering i fase 1. Bør bli beslutning: nei
- V12 – `dataklasse` er fri tekst og påkrevd. Alternativer: egen tabell, fast liste. Hvorfor: hvordan kunden godkjenner dataklasser er ikke bestemt (se B12). Bør bli beslutning: ja (B12)
- V13 – Demo-data: skrevet som CSV når bildet bygges og lastet med `COPY`, i stedet for `til_sql()` fra generatoren. Alternativer: kjøre generatoren ved oppstart som kontoscript. Hvorfor: ingen Python eller nett i varehus-containeren, og ingen SQL satt sammen av strenger. Bør bli beslutning: nei
- V14 – Lesebrukeren `datasheet_leser`: bare `USAGE` på `datasheet` og `SELECT` på views der; `REVOKE ALL` fra `PUBLIC` på skjemaet `public` og på databasen (også midlertidige tabeller); `default_transaction_read_only = on` og `statement_timeout = 30s`. Alternativer: bare `GRANT SELECT`. Hvorfor: rettighetene er sperren, resten er ekstra sikring. Kan bli mal for kundens tjenestekonto i godkjenningspakken. Bør bli beslutning: nei
- V15 – Views i varehuset: `person`, `virksomhet`, `konto_eier`, `rolle`, `familie`. Alternativer: flere eller færre. Hvorfor: dekker berikelse på fnr, orgnr og kontonr. Bør bli beslutning: nei
- V16 – Keycloak: fast utsteder med `KC_HOSTNAME=http://localhost:8080`; API-et henter nøkkelsettet internt fra `keycloak:8080`. `start-dev` med innebygd database. Alternativer: egen Postgres for Keycloak, to utstedere. Hvorfor: tokens hentet fra verten og fra containere blir like; Keycloak er bare et lokalt hjelpemiddel. Bør bli beslutning: nei
- V17 – Keycloak-klienten `datasheet-addin` er offentlig, har PKCE og legger inn `aud=datasheet-api` og `groups` uten sti (som Entra). Passordinnlogging (direct access grants) er slått på bare for røyktesten. Alternativer: egen testklient. Hvorfor: én klient er enklest; må aldri kopieres til produksjon. Bør bli beslutning: nei
- V18 – Navn: brukerne `saksbehandler`, `analytiker`, `dataansvarlig` i gruppene `saksbehandlere`, `analytikere`, `dataansvarlige`. Alternativer: samme navn på bruker og gruppe. Hvorfor: tydelig hva som er gruppe og hva som er person. Bør bli beslutning: nei
- V19 – addin-web: `Dockerfile` og `nginx.conf` ligger i `addin/`, ikke `deploy/`; `nginx-unprivileged`, CSP `default-src 'self'` og `frame-ancestors` for Office; port 8081 på verten, så 3000 er ledig for Vite i fase 2. Alternativer: egen mappe i `deploy/`. Hvorfor: tillegget bygges inn i samme bilde i fase 2. Bør bli beslutning: nei
- V20 – Migreringer: `alembic.ini` i `api/`, skriptene i `db/migrations/`, skrevet for hånd uten autogenerering; egen compose-tjeneste `migrering` med API-bildet. Tabelldefinisjoner i koden kommer i fase 1. Alternativer: kjøre migreringer når API-et starter. Hvorfor: B6 (jobb før nye containere starter) og flere API-kopier. Bør bli beslutning: nei
- V21 – Porter på verten, bare 127.0.0.1: api 8000, keycloak 8080, addin-web 8081, metadata 5434, varehus 5435. Alternativer: standardportene. Hvorfor: kolliderer ikke med kontoscript (5433) eller en lokal Postgres. Bør bli beslutning: nei
- V22 – CI: røyktesten kjører også i CI; bildene bygges først når tester og røyktest er grønne; GHCR-navnet skrives med små bokstaver; actions er låst til hovedversjon, ikke SHA. Alternativer: SHA-låsing nå. Hvorfor: SHA-ene kunne ikke slås opp uten nett mot GitHub; tas i fase 4. Bør bli beslutning: ja (B13)
- V23 – `.claude/settings.json` er ikke sjekket inn (har en lokal sti, `../kontoscript`, og personlige tillatelser); `.mcp/` står i `.gitignore` (absolutte stier). Alternativer: sjekke inn `settings.json`. Hvorfor: oppgaven sier ingen filer med lokale stier. Bør bli beslutning: nei (Alex avgjør)
- V24 – Kontoscript-filene er kopiert uendret og unntatt fra ruff. Alternativer: tilpasse dem til våre lint-regler. Hvorfor: lett å se at de er like originalen og å kopiere på nytt. Bør bli beslutning: nei
- V25 – Databricks-tester: markøren `databricks` hoppes over i `conftest.py` når `DATABRICKS_SERVER_HOSTNAME`, `DATABRICKS_HTTP_PATH` eller `DATABRICKS_TOKEN` mangler. Alternativer: én variabel. Hvorfor: dette er variablene databricks-sql-connector bruker. Bør bli beslutning: nei
- V26 – Røyktesten bruker `deploy/.env` hvis den finnes, ellers `deploy/.env.example`; i tillegg til `/meg` med gruppe sjekker den `/helse`, 401 uten og med ugyldig token, at migreringen gikk gjennom og at addin-web svarer. Bør bli beslutning: nei

### Foreslåtte beslutninger

Utkast. Ikke lagt inn i `docs/beslutninger.md`.

#### B9 – Reglene håndheves også i databasen (utkast)

Revisjonsloggen og publiserte spørringsversjoner er beskyttet med triggere i metadatabasen, ikke bare i API-et: `kjoring` avviser UPDATE, DELETE og TRUNCATE, og en publisert versjon kan bare trekkes. I produksjon kjører API-et med en egen databasebruker som ikke eier tabellene og bare har `SELECT`/`INSERT` på `kjoring`. Migreringene kjører med en annen bruker som eier skjemaet.

*Hvorfor:* den som eier en tabell, kan slå av triggere. Skiller vi eier og API-bruker, kan verken en feil i API-et eller et innbrudd i API-et endre loggen. Dette er et sterkt salgsargument overfor dataansvarlig.

#### B10 – Identitet og grupper fra tokenet (utkast)

API-et godtar bare RS256-tokens med riktig utsteder og publikum. Brukeren er `preferred_username`; gruppene er `groups`. I Entra er `groups` objekt-ID-er, ikke navn, så `tilgang.ad_gruppe` lagrer objekt-ID-en, og admin-web viser navnet. Appregistreringen i Entra settes til å sende bare grupper som er tildelt appen, slik at tokenet ikke flyter over (over 200 grupper sender Entra ingen liste).

*Hvorfor:* fase 1 bygger tilgangsstyringen på dette, og det er vanskelig å endre når kunder har lagt inn tilganger.

#### B11 – Postgres 17 som minste versjon for metadatabasen (utkast)

Metadatabasen krever PostgreSQL 17 eller nyere. Vi tester mot 17 i compose og CI.

*Hvorfor:* kundens administrerte Postgres (B5) må være en versjon vi tester mot, og 17 finnes hos alle store leverandører.

#### B12 – Godkjente dataklasser er driftsoppsett (utkast)

Hvilke dataklasser kanalen er godkjent for, settes av kundens drift i oppsettet (for eksempel `DATASHEET_TILLATTE_DATAKLASSER`), ikke i admin-web. API-et avviser kjøring av en versjon med en dataklasse som ikke står på listen. `sporring_versjon.dataklasse` er fri tekst og må stemme med listen.

*Hvorfor:* godkjenningen av kanalen er en beslutning kunden tar utenfor Datasheet (B2, B7). Analytiker og dataansvarlig skal ikke kunne utvide den selv.

#### B13 – Forsyningskjede i CI (utkast)

Fra fase 4 er alle GitHub Actions låst til commit-SHA og alle basisbilder til digest, i tillegg til versjonsnummer. Dependabot eller Renovate foreslår oppdateringer.

*Hvorfor:* kunden kjører bildene i sikker sone og vil spørre hvordan de er bygd. Signering og SBOM (B6) henger bare på greip hvis byggesteget også er låst.

### Avvik

- **Docker var av ved start.** `docker` fantes ikke i WSL fordi Docker Desktop-motoren ikke kjørte. Jeg startet Docker Desktop fra WSL; deretter virket alt. Ingen steg ble hoppet over.
- **actionlint er ikke installert.** Jeg kjørte den fra bildet `rhysd/actionlint:1.7.7` (og shellcheck fra samme bilde på skriptene). Grønt. **Workflowen er ikke kjørt på GitHub**, så publisering til GHCR og bygging der er ikke prøvd.
- **Mer enn oppgaven ba om:** lås på publiserte versjoner og parametere (V9) med tester, `deploy/uten-nett.yml` som kjører miljøet uten vei ut, og `deploy/README.md`.
- **Prosjektbeskrivelsen:** i tillegg til punktene i oppgaven endret jeg raden «Leveranse» i teknologitabellen (Helm i fase 4) og la til et punkt om Helm-chart i fase 4-sjekklisten, begge som følge av B5. Fase 1 fikk et eget punkt for koblingene (B4).
- **Datamodellen:** `påkrevd` heter `pakrevd` (bare ASCII). Lagt til: `id` i alle tabeller, `opprettet` (kobling, sporring, sporring_versjon, avvik), `godkjent` (tidspunkt) og `behandlet` (tidspunkt), og `kjoring_id` (UUID) ved siden av løpenummeret.
- **Generatorens `til_sql()` brukes ikke** (V13); dataene lastes med `COPY`.
- **Ikke verifisert:** innlogging mot ekte Entra ID; tester mot Databricks (hoppes over, ingen `DATABRICKS_*`); CI på GitHub.
- **Advarsel i pytest:** Starlette varsler at `TestClient` med `httpx` blir foreldet. Ufarlig nå; følg med ved oppgradering av FastAPI.

### Oppsummering

**Ferdig.** Porten er oppfylt og kjørt lokalt 2026-12-10:

- `bash deploy/roykttest.sh` fra tomme volumer: alle fem tjenester friske, migreringen gikk gjennom, `/helse` svarer, `/meg` avviser manglende og ugyldig token, token for `saksbehandler` gir gruppen `saksbehandlere`, addin-web svarer. Tar under 30 sekunder når bildene er bygd.
- `ruff check .` og `ruff format --check .`: grønt.
- `pytest`: 62 bestått, 2 hoppet over (Databricks).
- Også sjekket: hele miljøet starter fra tomme volumer på et internt Docker-nett uten vei ut, og innlogging og `/meg` virker der (`deploy/uten-nett.yml`). `analytiker` og `dataansvarlig` får også riktig gruppe.

**Slik starter du miljøet:**

```bash
cp deploy/.env.example deploy/.env
docker compose -f deploy/docker-compose.yml up -d --build
bash deploy/roykttest.sh
```

Testene: `cd api && uv sync`, last `api/.env.example` inn i miljøet (`set -a; . ./.env.example; set +a`) og kjør `uv run pytest`.

**Ikke verifisert:** CI på GitHub og publisering til GHCR (krever push), ekte Entra ID, Databricks.

**Se på først:**

1. Foreslåtte beslutninger B9–B13 over, særlig B10 (grupper som objekt-ID-er i Entra) og B12 (dataklasser).
2. `db/migrations/versions/0001_metadataskjema.py`: datamodellen blir vanskelig å endre når den først er i bruk, fordi migreringer bare kan utvides.
3. `api/app/palogging.py`: tokenkontroll og mellomlagring av nøkkelsettet.
4. Om `.claude/settings.json` skal sjekkes inn (V23).
5. At passordinnlogging i Keycloak-klienten (V17) aldri følger med til et ekte miljø.

## Fase 1 – Spørringsmotor

Status: ikke startet

Merk: koblingene `postgres` og `databricks` (B4), ruter under `/api/v1/` og migreringer som virker med to versjoner samtidig (B6).

## Fase 2 – Excel-tillegg

Status: ikke startet

## Fase 3 – Admin og styring

Status: ikke startet

## Fase 4 – Sikkerhet og leveranse

Status: ikke startet

Merk: Helm-chart, signerte bilder, SBOM, frakoblet installasjonspakke og oppgraderingstest (B5, B6).
