# Fremdrift

Oppdateres underveis i hver fase: plan før koding, hak av etter hvert steg, avvik og oppsummering til slutt. Sjekklistene og portene står i `docs/prosjektbeskrivelse.md`.

## Fase 0 – Fundament

Status: ferdig og slått sammen med `main`. Pushet til det private GitHub-repoet `alexD1990/datasheet` 2026-12-11, og CI er grønn på GitHub (se «Status 2026-12-11» under fase 2).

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

Utkastene ble godkjent av Alex og står nå som B9–B13 i `docs/beslutninger.md` (med endringer: B9 låser fra `til_godkjenning`, B10 har stabil `bruker_id` og v2-tokens, B11 har minste versjon 16, B12 hindrer også publisering).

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

1. Foreslåtte beslutninger B9–B13 (nå godkjent og flyttet til `docs/beslutninger.md`).
2. `db/migrations/versions/0001_metadataskjema.py`: datamodellen blir vanskelig å endre når den først er i bruk, fordi migreringer bare kan utvides.
3. `api/app/palogging.py`: tokenkontroll og mellomlagring av nøkkelsettet.
4. Om `.claude/settings.json` skal sjekkes inn (V23).
5. At passordinnlogging i Keycloak-klienten (V17) aldri følger med til et ekte miljø.

### Rettelser etter gjennomgang (del A)

Rettet direkte i `0001_metadataskjema.py`, fordi ingenting er satt i drift. Én commit per punkt.

- [x] A1 Versjonen er låst fra `til_godkjenning`; bare fire overganger; ingen egen godkjenning
- [x] A2 `kjoring.sql_hash`
- [x] A3 `UNIQUE (forrige_hash)`
- [x] A4 `kjoring.bruker_id` og `DATASHEET_OIDC_BRUKER_ID_CLAIM`; `/meg` returnerer begge
- [x] A5 Nøkkelsettet hentes uten lås; gruppeoverflyt avvises; Entra-oppsett i `deploy/README.md`
- [x] A6 Egen klient `datasheet-roykttest`; passordinnlogging av i `datasheet-addin`
- [x] A7 CI tester mot Postgres 16 og 17 (også kjørt lokalt mot 16)
- [x] A8 `.claude/settings.json` i `.gitignore`

Valg:

- V27 – Gruppeoverflyt: svarer 403 med teksten «Tokenet har for mange grupper til at tilgangen kan avgjøres. Kontakt IT.» og logger en advarsel med `bruker_id`. Alternativer: 401 som andre ugyldige tokens. Hvorfor: tokenet er ekte, så en ny innlogging hjelper ikke; brukeren og IT må få vite hva som er galt. Bør bli beslutning: nei (dekket av B10)
- V28 – `opprettet_av` og `godkjent_av` inneholder `bruker_id`, ikke brukernavn. Alternativer: brukernavn. Hvorfor: kontrollen mot egen godkjenning må bruke en ID som ikke kan endres. Bør bli beslutning: nei (følger av B10)
- V29 – Nye versjoner må settes inn som `utkast` uten godkjenning, og godkjenningsfeltene kan bare settes ved `til_godkjenning → publisert`. Ved avvisning (`→ utkast`) kan de ikke settes. Alternativer: tillate innsetting med annen status. Hvorfor: ellers kunne man gå forbi godkjenningsflyten med en INSERT. Bør bli beslutning: nei (del av B9)
- V30 – Nøkkelsettet: når en henting pågår, venter andre forespørsler bare hvis vi ikke har nøkler fra før. Ved nøkkelrotasjon kan en forespørsel med ny nøkkel-ID derfor bli avvist i de sekundene hentingen pågår. Alternativer: la alle med ukjent nøkkel-ID vente. Hvorfor: en treg identitetsleverandør skal ikke stoppe alle; rotasjon er sjelden og varsles på forhånd. Bør bli beslutning: nei

## Fase 1 – Spørringsmotor

Status: ferdig og slått sammen med `main` 2026-12-10. Pushet til GitHub 2026-12-11.

Merk: koblingene `postgres` og `databricks` (B4), ruter under `/api/v1/` og migreringer som virker med to versjoner samtidig (B6).

### Plan

Moduler som i prosjektbeskrivelsen: `nokkeltyper.py`, `sqlkontroll.py`, `koblinger/`, `logg.py`, `katalog.py`, `tilgang.py`, `kjoring.py`, ruter i `main.py`. Nye migreringer lages som `0002` osv.; `0001` røres ikke lenger.

- [x] Databasebrukere (B9): migrering `0002` gir `datasheet_api` bare `SELECT` på katalogtabellene og `SELECT`/`INSERT` på `kjoring`; compose oppretter innloggingen; API-et kobler til som `datasheet_api`. Tester: kan ikke endre loggen, ikke slå av triggerne
- [x] Nøkkeltyper bygget på `norsk.py`: fnr (Tenor, D-nummer), orgnr, kontonr; normalisering, duplikater, grunn for ugyldige, øvre grense
- [x] SQL-kontroll med sqlglot i koblingens dialekt: én `SELECT`/`WITH`, ingen DML/DDL noe sted, ingen `SELECT INTO`/`FOR UPDATE`, sperreliste for funksjoner, parametere stemmer med de erklærte, `:nokler`/`:bruker` reservert, berikelse krever `:nokler` og kolonnen `nokkel`
- [x] Koblinger med felles grensesnitt: `postgres` (skrivebeskyttet transaksjon, tidsavbrudd, `application_name`), `databricks` (enhetstester, integrasjon hoppes over), hemmelighet fra miljøvariabelen `hemmelighet_ref` peker på, bolker for nøkler
- [x] Revisjonslogg: hash over et fast utvalg av felt inkludert `sql_hash`, skriving etter tur med advisory lock, verifisering som finner endrede, slettede og innsatte rader
- [x] Katalog: opprett utkast (med SQL-kontroll), send til godkjenning, publiser (SQL-kontroll på nytt, dataklasse må være godkjent (B12), forrige publiserte trekkes)
- [x] Tilgang: grupper, formål, dataklasse, radgrense, grense per time; avviste forsøk logges som `avvist`
- [x] Endepunkter: `GET /api/v1/katalog`, `POST /api/v1/kjor/{id}`, `POST /api/v1/berik/{id}`, `GET /api/v1/styring/logg/verifiser`
- [x] Demospørringer: tre publiserte spørringer via egen compose-tjeneste (bare utvikling)
- [x] Røyktest utvidet med kjøring, berikelse, verifisering og at `analytiker` nektes
- [x] Dokumentasjon: hash-utvalget og flyten i `docs/arkitektur.md`, oppsett i README-ene
- [x] Port 1: kjør alt fra tomme volumer, ruff, pytest (Postgres 17 og 16), røyktest, og uten nett

### Valg tatt underveis

- V31 – Nøkkellisten per dialekt: Postgres binder den som én matrise (`= ANY(:nokler)`), Databricks bruker `IN (:nokler)`, som koblingen skriver om med sqlglot til bundne parametere i bolker på 1000. SQL-kontrollen krever riktig form for dialekten. Alternativer: midlertidig tabell, `IN` overalt. Hvorfor: én bundet verdi i Postgres gir én plan og ingen grense på antall; Databricks har ikke matriseparametere. Bør bli beslutning: nei
- V32 – `hemmelighet_ref` må være navnet på en miljøvariabel som starter med `DATASHEET_KOBLING_`. Alternativer: hvilken som helst variabel, en hemmelighetstjeneste. Hvorfor: ellers kunne en kobling peke på metadatabasens adresse eller andre hemmeligheter. Hemmelighetstjeneste (Key Vault) kan komme i fase 4. Bør bli beslutning: nei
- V33 – Parameterverdier lagres som tekst i `kjoring.parametre` (tall, datoer og nøkler). Alternativer: JSON-tall. Hvorfor: JSONB kan skrive tall om (`1.50` → `1.5`), og da stemmer ikke hashen lenger. Bør bli beslutning: nei (del av hash-utvalget i `docs/arkitektur.md`)
- V34 – Avviste forsøk logges med forespørselen slik den kom, men avkortet: høyst 50 parametere, 1000 tegn per verdi og `DATASHEET_MAKS_NOKLER` elementer per liste. NUL byttes med U+FFFD i all tekst før hashing. Alternativer: ikke logge parametere for avviste forsøk. Hvorfor: et avvist forsøk er ofte det mest interessante i en revisjon, men en klient skal ikke kunne fylle loggen eller stoppe loggskrivingen. Bør bli beslutning: nei
- V35 – Rekkefølgen på sjekkene: publisert (404, ikke logget) → *(fra A2: grense for avviste forsøk (429))* → gruppe (403) → dataklasse (403) → grense per time (429) → riktig endepunkt (400) → formål (400) → parametere (400). Alle etter 404 logges som `avvist`. Alternativer: logge også 404. Hvorfor: uten publisert versjon finnes det ingen `versjon_id` å logge mot (fremmednøkkel); oppslag på ID-er avslører ikke noe, fordi katalogen bare viser det brukeren har tilgang til. Bør bli beslutning: nei
- V36 – Grensen per time teller alle rader i loggen for brukeren, også avviste. Alternativer: bare vellykkede. Hvorfor: ellers kan grensen brukes til å prøve seg fram uten stopp. Bør bli beslutning: nei. *Erstattet av rettelse A2 (V48): avviste forsøk har egen grense.*
- V37 – Med flere grupper gjelder den rauseste tilgangen: formål kreves bare hvis alle gruppene krever det, og radgrensen er den høyeste. Alternativer: den strengeste. Hvorfor: tilgang gis til grupper (B1); en bruker i to grupper skal ha minst det hver gruppe gir. Bør bli beslutning: ja. *Erstattet av B16: formål kreves hvis minst én gruppe krever det.*
- V38 – Dataklassen sjekkes både ved publisering og ved hver kjøring. Alternativer: bare ved publisering. Hvorfor: blir en dataklasse tatt ut av oppsettet, skal publiserte spørringer med den stoppe straks. Bør bli beslutning: nei (følger av B12)
- V39 – Databricks-driveren er med i API-bildet (75 → 182 MB, pandas og pyarrow). Alternativer: eget bilde for Databricks, valgfri installasjon. Hvorfor: alt skal kunne installeres uten nett; ett bilde er enklest å drifte. Bør bli beslutning: nei
- V40 – Demospørringene lages av en egen compose-tjeneste (`demosporringer`) med API-bildet og eier-adressen; `api` venter på den i compose. Testbrukerne har faste ID-er i realmen. Alternativer: migrering, SQL-fil. Hvorfor: oppgaven sa ikke migrering; skriptet går gjennom `katalog.py`, så demoen følger de samme reglene som admin-web vil gjøre. Bør bli beslutning: nei
- V41 – `sql_hash` er SHA-256 av SQL-teksten som faktisk ble sendt. Med bolker er tekstene skilt med NUL. For avviste forsøk og feil er det hashen av versjonens SQL. Alternativer: alltid versjonens SQL. Hvorfor: viser nøyaktig hva plattformen fikk, også Databricks-omskrivingen og merkelappen. Bør bli beslutning: nei. *Erstattet av rettelse A4: alltid versjonens SQL.*
- V42 – Tomme celler i nøkkellisten hoppes over uten å regnes som ugyldige; duplikater fjernes og første forekomst beholdes. Alternativer: rapportere tomme som ugyldige. Hvorfor: en markert kolonne i Excel har ofte tomme celler. Bør bli beslutning: nei
- V43 – Feil fra plattformen gir 502 og tidsavbrudd 504, med en kort norsk melding uten detaljer. Detaljene går til applikasjonsloggen med `kjoring_id`. Alternativer: sende feilteksten til brukeren. Hvorfor: feiltekster fra databasen kan avsløre tabell- og kolonnenavn. Bør bli beslutning: nei
- V44 – Parametertyper: `tekst` (høyst 1000 tegn, ingen kontrolltegn), `tall` (heltall bevares, desimal med komma eller punktum), `dato` (ÅÅÅÅ-MM-DD eller DD.MM.ÅÅÅÅ), `fnr`/`orgnr`/`kontonr` (normaliseres). Alternativer: bare ISO-datoer. Hvorfor: saksbehandlere skriver norske datoer. Bør bli beslutning: nei
- V45 – Én kobling med tilkoblingspool per (dialekt, `hemmelighet_ref`), laget ved første bruk. Ny hemmelighet krever omstart av API-et. Alternativer: lese hemmeligheten på nytt ved hver kjøring. Hvorfor: enkelt, og omstart er normalt ved rotasjon i Kubernetes. Bør bli beslutning: nei
- V46 – Ruff-regelen E501 (linjelengde) er slått av. `ruff format` bryter vanlig kode, og det som er igjen, er SQL-strenger. Alternativer: `noqa` på hver linje. Hvorfor: SQL leses best hel. Bør bli beslutning: nei

### Foreslåtte beslutninger

Utkastene ble godkjent av Alex og står nå som B14–B17 i `docs/beslutninger.md` (med endringer: B14 har lagringstid satt av kunden og perioder med kontrollpunkt før piloten, B15 er HMAC med nøkkel fra hemmelighetslageret pluss kontrollpunkter til kundens logginnsamling, B16 krever formål hvis minst én gruppe krever det, B17 krever OAuth M2M før et ekte arbeidsområde).

### Avvik

- Databricks-pålogging er token i adressen, ikke OAuth M2M som i prosjektbeskrivelsen. B17 krever OAuth M2M før et ekte arbeidsområde; ikke laget ennå.
- Analytikerens testkjøring med lav radgrense (flyten «en ny spørring», steg 1) er ikke laget; den hører til admin-web i fase 3. `katalog.py` har funksjonene den trenger.
- `requirements.lock` manglet `sqlglot`, så API-bildet ville feilet. Rettet, og en test passer nå på at låsefilen har alt `pyproject.toml` krever.
- Testene fant en feil underveis: NUL i formål eller parametere stoppet loggskrivingen, så forsøket ble avvist uten loggrad. Rettet (V34) med egen test.
- I compose venter `api` på `demosporringer`. Det er bare i utviklingsoppsettet; Helm-chartet (fase 4) får ikke demospørringer.
- Ingen kostnadsgrense for Databricks ennå, bare tidsavbrudd og radgrense.

### Ikke verifisert

- **Databricks:** ingen integrasjonstest er kjørt (mangler test-arbeidsområde). Ikke sjekket mot ekte Databricks: `SET STATEMENT_TIMEOUT`, omskrivingen av `IN (:nokler)`, at merkelappen synes i spørringshistorikken, og at driveren 2.0.10 binder parametere som forventet.
- **Ekte Entra ID:** bare Keycloak og falske tokens; `oid`, v2-tokens og gruppeoverflyt er testet med falske tokens.
- **CI på GitHub:** ikke pushet. Arbeidsflyten er uendret i fase 1, og røyktesten bruker nå `python3` på løperen (finnes på `ubuntu-latest`).
- **Ytelse:** ikke målt med 5000 nøkler eller store svar. Radene holdes i minnet til de er sendt (høyst `maks_rader` + 1).
- **Flere API-kopier:** skriving til kjeden er testet med 16 tråder og egne tilkoblinger i én prosess. Låsen ligger i databasen, så det er det samme, men ikke kjørt med flere containere.

### Se på først

1. `kjoring.grunn` og `kjoring.hash_versjon` (migrering `0003` og `0004`, V47, V52). Loggens form er vanskelig å endre senere.
2. Grensen for avviste forsøk (V48) i `api/app/kjoring.py`: rekkefølgen og at forsøk over grensen ikke logges.
3. Hvordan HMAC-nøkkelen skal leveres og tas vare på hos kunden (`deploy/README.md`), og bytte av nøkkel sammen med periodene i B14.
4. B17 (OAuth M2M) før noen kobler til et ekte arbeidsområde.
5. Bildestørrelsen (V39), hvis kundene har strenge krav til hva som ligger i bildet.

### Oppsummering

Fase 1 er ferdig på `fase-1-sporringsmotor` (ikke merget, ikke pushet). API-et har katalog, kjøring med parameterskjema, berikelse med nøkkelvalidering og verifisering av revisjonsloggen. Alle kjøringer, også avviste, logges i hash-kjeden før svaret gis. Koblinger finnes for Postgres (testet mot demo-varehuset) og Databricks (enhetstester).

Port 1: ruff er grønn. pytest gir 315 bestått og 3 hoppet over (Databricks), mot både Postgres 17 og 16. Røyktesten går gjennom fra tomme volumer: kjøring, berikelse med ugyldig nøkkel, formål som kreves, analytiker nektes, saksbehandler nektes styring og loggen er hel. Kjøring og katalog virker også uten nett (`uten-nett.yml`). Sikkerhetsreglene har egne tester: SQL-injeksjon i parametere og nøkler, ulovlige setninger (også i CTE), manglende tilgang, manglende formål, dataklasse som ikke er godkjent, `:bruker` og `:nokler` som ikke kan settes, og at endrede, slettede og innsatte loggrader oppdages.

### Rettelser etter gjennomgang

Gjort 2026-12-10 etter Alex' gjennomgang. Ruff er grønn. pytest gir 391 bestått og 3 hoppet over (Databricks) mot både Postgres 17 og 16. Røyktesten går gjennom fra tomme volumer, nå også med HMAC-verifisering av loggen og en sjekk av at API-et ikke starter uten nøkkelen. Kjøring og katalog virker uten nett (`uten-nett.yml`). Etter sammenslåingen er pytest og røyktesten kjørt på nytt på `main`: grønt.

Plan: én commit per punkt i del A med tester, deretter B14–B17 i `docs/beslutninger.md` (del B) og sammenslåing med `main` (del C). Skjemaendringer som nye migreringer (`0003`, `0004`), ikke endringer i `0001`/`0002`.

- [x] A1 Databricks-funksjoner som når ut av sonen i sperrelisten; filstier som tabell; rettigheter for tjenestekontoen i `deploy/README.md`
- [x] A2 Grensen per time teller bare `ok`, `feil` og `tidsavbrudd`; egen grense for avviste forsøk (`DATASHEET_MAKS_AVVISTE_PER_TIME`); én loggrad når den nås, så 429 uten loggrad
- [x] A3 Formål kreves hvis minst én gruppe krever det (B16)
- [x] A4 `sql_hash` er alltid SHA-256 av `versjon.sql`
- [x] A5 HMAC i hash-kjeden, versjon 2, nøkkel fra `DATASHEET_LOGG_HMAC_NOKKEL` (B15)
- [x] A6 Databricks-tokenet holdes ute av feilmeldinger, logger og `repr`
- [x] Ruff, pytest mot Postgres 17 og 16, røyktest fra tomme volumer
- [x] B B14–B17 i `docs/beslutninger.md`; punkt for B14 og B15 i fase 4-sjekklisten
- [x] C Slå sammen `fase-1-sporringsmotor` med `main`

Valg:

- V47 – Grunnen til et avvist forsøk lagres i ny kolonne `kjoring.grunn` (migrering `0003`), for alle avviste forsøk, ikke bare grensen. Feltet er med i hashen. Alternativer: legge grunnen i `parametre`. Hvorfor: oppgaven ber om en tydelig grunn i loggen, og den hører ikke sammen med det brukeren sendte. Bør bli beslutning: nei
- V48 – Grensen for avviste forsøk sjekkes rett etter 404, før gruppe og dataklasse, og regnes glidende over siste time per `bruker_id`. Raden som markerer grensen, er forsøket når antall avviste er lik grensen; forsøk etter det gir 429 uten loggrad og uten `kjoring_id`, men med en advarsel i applikasjonsloggen. Samtidige forsøk akkurat ved grensen kan gi mer enn én slik rad. Alternativer: lås per bruker. Hvorfor: et par ekstra rader er ufarlig; poenget er at loggen ikke kan fylles. Bør bli beslutning: nei
- V49 – `Kjoremotor.klokke` kan byttes, så testene kan flytte tiden fram en time i stedet for å vente eller endre loggrader. `tid` i loggen settes fortsatt av `logg.skriv`. Bør bli beslutning: nei
- V50 – Sperrelisten bruker prefiksene `read_` (alle `read_*`-funksjoner, også `read_files`, `read_kafka`, `read_statestore`, `read_csv`) og `ai_`, og i tillegg `secret`, `try_secret`, `http_request`, `remote_query`, `vector_search`, `cloud_files`, `event_log`, `try_reflect` og `identifier`. Navnet hentes fra `Anonymous` og fra alle navnene sqlglot kjenner en funksjonsklasse under (`ReadCSV.name` er stien, ikke navnet). Tabeller som er filstier (`` csv.`/sti` ``, `` `/Volumes/...` ``) avvises. Alternativer: bare de navngitte funksjonene. Hvorfor: et prefiks fanger nye funksjoner i samme familie. Bør bli beslutning: nei
- V51 – `IDENTIFIER(...)` er sperret. Hvorfor: `IDENTIFIER(:tabell)` lar en parameter bestemme hvilken tabell som leses, og da gjelder ikke godkjenningen av SQL-en lenger. Bør bli beslutning: nei
- V52 – Hash-versjonen lagres per rad (`kjoring.hash_versjon`, migrering `0004`, standard 1 så forrige API-versjon kan skrive). Versjon 1 godtas ikke av verifiseringen, fordi eieren kan beregne den uten nøkkel og ellers kunne nedgradere kjeden. Nøkkelen må ha minst 32 tegn; mellomrom foran og bak fjernes. Alternativer: godta versjon 1 for gamle rader. Hvorfor: det finnes ingen ekte loggdata ennå. Bør bli beslutning: nei (del av B15)
- V53 – Oppsettet har `hide_input_in_errors`. Hvorfor: uten den skrev pydantic hele oppsettet, med passordet i metadata-adressen, til loggen når en variabel manglet. Funnet under A5. Bør bli beslutning: nei
- V54 – Koblingen tolker adressen når den lages, avviser navn som `token`, `secret` og `password` i spørrestrengen (SQLAlchemy skjuler bare passordet), vasker alle feil fra driveren for hemmeligheten (også URL-kodet) og hever med `from None`. Fra en DBAPI-feil tas bare feilen fra driveren, ikke SQL-en og parameterne. Bør bli beslutning: nei
- V55 – `Resultat.sql_tekster` er beholdt, men bare til tester og feilsøking etter A4. Bør bli beslutning: nei

Avvik:

- **Dataene i utviklingsvolumene må slettes.** Rader skrevet før A5 har hash-versjon 1 og blir rapportert som feil ved verifisering. Start med `docker compose -f deploy/docker-compose.yml down -v`.
- **`kjoring.grunn` var ikke bedt om**, men trengtes for «ett avvist forsøk med en tydelig grunn» (V47).
- **Rekkefølgen på sjekkene er endret** (V35): grensen for avviste forsøk kommer nå før gruppe og dataklasse.
- **B15-kontrollpunktene er ikke laget**, bare HMAC. De kommer i fase 3 eller 4 (B15).
- **Bytte av HMAC-nøkkel** er ikke støttet ennå; det kommer naturlig med periodene i B14.
- **Første pytest-kjøring på `main` feilet** med én feil etter 0,4 s, fordi databasene var stoppet etter sjekken uten nett. Ikke en feil i koden: etter at røyktesten startet miljøet igjen, var alt grønt (391 bestått). Ingen rettelse på `main` trengtes.

## Fase 2 – Excel-tillegg

Status: bygget, testet av Alex i ekte Excel på Windows (med Keycloak) i tre runder, merget til `main` og pushet 2026-12-11. Se «Status 2026-12-11» under. **Port 2 er ikke oppfylt:** den krever en testbruker som ikke er Alex, i ekte Excel, med pålogging gjennom Entra ID. Entra er fortsatt ikke prøvd mot en ekte tenant. Avsnittene under om hva som «ikke er prøvd i Excel» er skrevet før testene og gjelder ikke lenger, bortsett fra Entra.

### Plan

All Excel-kode ligger bak grensesnittet `ExcelFlate` (Office.js og en falsk i minnet), og all pålogging bak `Palogging` (Keycloak med PKCE og Entra med Nested App Authentication). Resten av tillegget kjenner bare grensesnittene.

- [x] API: CORS med tillatte opphav fra oppsettet, uten jokertegn
- [x] API: `GET /api/v1/katalog/{id}` (parameterskjemaet for én spørring, brukes av «Oppdater»)
- [x] Keycloak: `datasheet-addin` får adressene til Vite og addin-web
- [x] `addin/`: Vite, TypeScript (strict), ESLint, Vitest, Playwright
- [x] `ExcelFlate` med falsk implementasjon og Office.js-implementasjon; skriving i bolker
- [x] `Palogging`: Keycloak (OIDC, PKCE) og Entra (NAA, MSAL) med enhetstester
- [x] Nøkkeltyper og gjenkjenning av typen i en markering
- [x] API-klient og norske feilmeldinger (401, 403, 429, 502, 504, nett)
- [x] «Hent data»: katalog, parameterskjema med validering, formål i økten, tabell på nytt ark, avkortet, metadata ved tabellen
- [x] «Berik kolonne» fra oppgaveruten og høyreklikk
- [x] «Oppdater»
- [x] Manifest med oppgaverute og høyreklikkmeny; adressen settes ved bygging eller utrulling; validering
- [x] Nettleservariant med falsk arbeidsbok
- [x] `addin-web`: byggesteg, oppsett og manifest fra miljøet, CSP bare for det som trengs
- [x] HTTPS i utvikling: Vite leser sertifikatstien fra miljøet
- [x] Playwright mot compose; røyktesten sjekker oppgaverute og manifest
- [x] Porten for økten: ruff, pytest (16 og 17), eslint, tsc, vitest, playwright, røyktest fra tomme volumer, uten nett
- [x] Dokumentasjon og «Det Alex må gjøre»
- [ ] **Port 2** (ekte bruker i ekte Excel med Entra): ikke mulig i denne økten

### Rettelser etter gjennomgang

- [x] A1 B18–B20 i `docs/beslutninger.md`; retningsregelen i CLAUDE.md presisert
- [x] A2 B19 i tillegget: flere treff fyller ingen verdier, statuskolonnen sier «N treff – bruk Hent data» (Vitest og Playwright)
- [x] A3 «Oppdater» uten plass tilbyr nytt ark (V73)
- [x] A4 Node 22 i bygg, CI og `engines`/`.nvmrc`; nyere verktøy (V74)
- [x] Alt grønt: ruff, pytest (408 bestått, 3 hoppet over, på 16 og 17), eslint, tsc, vitest (46), playwright (5), røyktest fra tomme volumer

Valg:

- V73 – «Oppdater» uten plass: kjøringen er gjort, og tillegget spør «Legg på nytt ark» eller «Forkast svaret». Nytt ark: svaret skrives som ny tabell på et nytt ark, metadataene flyttes til den nye tabellen (den gamle mister dem og kan ikke oppdateres videre), og det gamle arket røres ikke. Forkast: tabellen er uendret, og meldingen sier at kjøringen likevel er logget. Alternativer: alltid nytt ark uten spørsmål; flytte dataene under tabellen. Hvorfor: brukeren skal ikke miste data hun har fått logget, men heller ikke få et ark hun ikke vil ha. Bør bli beslutning: nei
- V74 – Node 22.23.5 (`.nvmrc`, `engines: >=22.12.0 <23`). Byggesteget i addin-web bruker `node:22.23.5-alpine3.23`; CI leser `.nvmrc`. Vitest er oppgradert til 5.1.2 og TypeScript til 6.0.3 (typescript-eslint 8.75 krever `<6.1`, så ikke 7). `@types/node` følger Node 22 (22.20.8). Vite 8.4, ESLint 10.16 og msal-browser 5.31 var allerede nyeste. Playwright er beholdt på 1.65.2, fordi en ny versjon krever en ny nettleser som ikke kan lastes ned her. Maskinen har bare Node 20, så Vitest, `tsc`, ESLint, bygg og `npm install` kjøres med `bash addin/scripts/node22.sh <kommando>` i `node:22.23.5-bookworm-slim` (glibc, så `node_modules` fra verten virker i begge). Playwright kjøres fortsatt fra verten med Node 20 (den trenger bare å starte Vite og Chromium). Bør bli beslutning: nei

### Valg tatt underveis

- V56 – Tillegget er skrevet i vanlig TypeScript med DOM, uten rammeverk (React, Fluent UI). Den eneste kjøretidsavhengigheten er `@azure/msal-browser`, og den lastes bare når Entra er valgt. Alternativer: React med Fluent UI. Hvorfor: oppgaven ba om få avhengigheter; oppgaveruten er liten, og hver avhengighet må godkjennes av kundens sikkerhetsfolk. Bør bli beslutning: nei
- V57 – *(Erstattet av V74: Node 22.)* Verktøyversjonene fulgte Node 20 (20.20.1 lokalt og i bygget): Vitest 4.1, TypeScript 5.9 (typescript-eslint støtter ikke 6.x ennå), Vite 8, ESLint 10. Alle versjoner er låst eksakt i `package.json` og `package-lock.json`. Alternativer: Node 22 med Vitest 5. Hvorfor: Node 20 er det som finnes på maskinen. Bør bli beslutning: nei; bytt til Node 22 når det passer, før Node 20 går ut av støtte (april 2026 er passert, så det bør gjøres i fase 4)
- V58 – Metadata til en hentet tabell (spørrings-ID, navn, parametere, formål, `kjoring_id`, tid) lagres i arbeidsbokens innstillinger (`Office.context.document.settings`, nøkkel `datasheet.tabell.<tabell-ID>`) som JSON, ikke i cellene. Alternativer: skjult ark, egendefinerte XML-deler, navngitte områder. Hvorfor: innstillingene følger filen, synes ikke i dataene og er enklest. Ulempe: tabell-ID-en endres hvis brukeren kopierer arket; da finner «Oppdater» ingen metadata og sier det. Formål lagres i filen; det er samme opplysning som i loggen. Bør bli beslutning: nei
- V59 – Kolonner som bare har tekst som ser ut som tall (fnr, orgnr, kontonr, postnummer), får tekstformat (`@`) før skriving, så Excel ikke fjerner ledende nuller. Alternativer: alle kolonner som tekst. Hvorfor: tall skal fortsatt kunne summeres. Bør bli beslutning: nei
- V60 – Svaret skrives i bolker på høyst 20 000 celler per `sync()`. Alternativer: alt i ett kall. Hvorfor: Office.js har en grense på størrelsen per kall (5 MB i Excel på nettet). Bør bli beslutning: nei
- V61 – Nøkkeltype i en markering: tomme celler hoppes over, første celle er overskrift hvis den har bokstaver og ikke er en gyldig nøkkel, og typen er den flest celler er gyldige for (uavgjort: fnr før orgnr før kontonr). Bare berikelser med den typen vises. Serveren har siste ord: ugyldige nøkler fra svaret merkes, selv om tillegget mente de var gyldige. Bør bli beslutning: nei
- V62 – Berikelse med flere rader per nøkkel viser **første rad** og skriver «N treff, viser første» i statuskolonnen; radene i arket flyttes eller kopieres aldri. Ingen treff gir «Ingen treff». Ugyldige nøkler får «Ugyldig: grunn» og rød bakgrunn. Tomme celler får ingenting. Statuskolonnen heter «Datasheet-status» og står ytterst til høyre. Alternativer: én rad per treff (setter inn rader), slå sammen verdiene. Hvorfor: brukeren har bygd arket sitt rundt radene; å sette inn rader ødelegger formler og sorteringer. Vil hun se alle treff, bruker hun «Hent data». Bør bli beslutning: ja. *Erstattet av B19: ved flere treff fylles ingen verdier.*
- V63 – Nye kolonner skrives rett til høyre for markeringen. Står det data der, spør tillegget og **setter inn** nye kolonner (det som står der flyttes til høyre); det overskriver aldri. Uten overskrift i markeringen skrives overskriftene i raden over hvis den finnes og er tom. Alternativer: overskrive etter bekreftelse. Hvorfor: «aldri overskrive uten bekreftelse» er oppfylt strengere ved at ingenting overskrives i det hele tatt. Bør bli beslutning: nei
- V64 – «Oppdater» kjører på nytt med samme parametere og erstatter tabellen på samme sted og med samme navn. *(Endret ved A3, se V73: er det ikke plass, tilbys et nytt ark.)* Formål: tomt felt eller samme formål som sist gir spørsmålet «Bruke samme formål som sist?»; et nytt formål brukes uten spørsmål. Alternativer: sjekke plassen før kjøringen. Hvorfor: størrelsen er ukjent før svaret kommer. Bør bli beslutning: nei
- V65 – Formål huskes i `sessionStorage` (til tillegget lukkes), ikke i filen eller lokalt lager. Hvorfor: oppgaven sa «for økten»; et formål hører til én sak. Bør bli beslutning: nei
- V66 – Oppsettet (API-adresse, påloggingstype, klient-ID-er) leses ved oppstart fra `oppsett.json` hos addin-web, laget fra miljøvariabler. Samme bygg brukes hos alle kunder. Alternativer: bygge per kunde med Vite-miljøvariabler. Hvorfor: kunden kan bytte adresse eller fra Keycloak til Entra uten nytt bygg, og bildet er det samme som er signert. Bør bli beslutning: nei
- V67 – Keycloak-innlogging: autorisasjonskode med PKCE (S256) i et sprettoppvindu (nettleser) eller en Office-dialog (Excel), tilbake til `palogging.html` på samme opphav. Tokens holdes bare i minnet; fornyes med refresh-token. Innloggingssiden lager selv adressen til Keycloak fra `oppsett.json`, så den kan ikke brukes til å sende noen videre (ingen åpen omdirigering). Oppdagelsen godtas bare hvis endepunktene har samme opphav som utstederen. Bør bli beslutning: nei
- V68 – Entra: `createNestablePublicClientApplication` med `acquireTokenSilent`, og sprettopp bare når brukeren trykker «Logg inn». MSAL-cachen ligger i `sessionStorage`. Bør bli beslutning: nei
- V69 – Manifestet er XML (ikke det nye JSON-manifestet), krever ExcelApi 1.9 og SharedRuntime 1.1, og høyreklikkmenyen kjører `berikKolonne` i den delte kjøretiden. Knappen ligger på fanen Data. Alternativer: JSON-manifest (Teams-format). Hvorfor: XML-manifestet støttes for høyreklikkmeny i Excel og sentralisert utrulling i dag; JSON-manifestet er fortsatt forhåndsversjon for Excel. Bør bli beslutning: nei
- V70 – Nettleservarianten (`nettleser.html`) kjører oppgaveruten med den falske arbeidsboken og Keycloak-sprettopp. Playwright tester den mot Vite på port 3000 og ekte compose. Den er ikke med i addin-web-bildet. Alternativer: teste Office.js-koden i Excel på nettet med Playwright. Hvorfor: krever Microsoft-konto og nett; ikke mulig i CI eller uten Alex. Bør bli beslutning: nei
- V71 – addin-web-bildet: Vite-bygg i et eget steg (`node:20.20.1-alpine3.23`), nginx (`nginx-unprivileged`) ved kjøring. Ved oppstart lager `docker/15-datasheet-oppsett.envsh` `oppsett.json`, `manifest.xml` og CSP-adressene fra miljøvariabler, og sjekker hver verdi mot et strengt mønster (https, bare trygge tegn) før den skrives. Feil oppsett stopper containeren med en norsk melding. CSP: `script-src 'self' https://appsforoffice.microsoft.com`, `connect-src 'self'` + API + innlogging, `frame-ancestors` for Office. Bør bli beslutning: nei
- V72 – Statiske filer bygges med relative stier (`base: "./"`), så addin-web kan stå under en understi hos kunden. Bør bli beslutning: nei

### Foreslåtte beslutninger

Utkastene ble godkjent av Alex og står nå som B18–B20 i `docs/beslutninger.md`. B19 ble endret: ved flere treff fylles ingen verdier for nøkkelen (ikke første rad). V62 er erstattet av B19.

### Avvik

- **Tillegget er ikke prøvd i Excel.** All Office.js-kode (`src/excel/office.ts`, `src/taskpane.ts`, Office-dialogen og `Office.actions.associate`) er bare typesjekket og lintet. Logikken over grensesnittet er testet med den falske arbeidsboken.
- **Entra er bare testet med falske MSAL-svar.** Ingen ekte token fra Entra er brukt.
- **Manifestvalideringen krever nett:** `npx office-addin-manifest validate` sender manifestet til Microsofts tjeneste. Den ble kjørt og sa «The manifest is valid». Versjonen måtte være minst 1.0.0.0, så den er satt til det.
- **Ikonene er enkle, genererte PNG-er** (grønn rute), ikke en designet logo.
- **Den falske arbeidsboken mister ledende null som Excel** når en verdi skrives inn som tall. Playwright-testen sjekker derfor at berikelsen virker for et fnr uten ledende null.
- **«Oppdater» kjører før plassen sjekkes** (V64). Rettet ved A3 (V73): brukeren får tilbud om nytt ark.
- **Keycloak-realmen importeres bare ved første oppstart.** Etter endringen i `datasheet-addin` må Keycloak-containeren lages på nytt (`up -d --force-recreate keycloak`) eller volumene slettes. Sjekken av riktig opphav fant dette.
- **Sjekken uten nett feilet første gang** fordi miljøet byttet nett mens containerne kjørte (navneoppslaget for `metadata` feilet i `migrering`). Etter `down` og ny start uten nett var alt grønt. Ikke en feil i koden.

### Ikke verifisert

- **Excel på Windows og Excel på nettet:** oppgaveruten, høyreklikkmenyen, den delte kjøretiden, `workbook.settings`, tekstformat, innsetting av kolonner og skriving i bolker med Office.js.
- **Office-dialogen for Keycloak-innlogging** (`displayDialogAsync` og `messageParent`).
- **Entra NAA** med ekte appregistrering, også sprettopp-reserven og at API-et godtar tokenet (v2, `oid`, grupper).
- **CSP-en i Excel:** om office.js trenger flere adresser enn `appsforoffice.microsoft.com` (f.eks. for språkfiler) i alle versjoner av Excel.
- **Ytelse:** skriving av 10 000+ rader i ekte Excel er ikke målt; den falske arbeidsboken viser bare at bolkene blir riktige.
- **CI på GitHub:** ikke pushet. Jobbene `tillegg` og Playwright i `roykttest` er nye og ikke kjørt på GitHub.
- **Tilgjengelighet:** ingen sjekk med skjermleser.

### Det Alex må gjøre

1. **Utviklersertifikat og tillegget fra WSL.**
   - I PowerShell på Windows: `npx office-addin-dev-certs install`. Det lager og installerer et sertifikat for `localhost` som Windows stoler på (i `%USERPROFILE%\.office-addin-dev-certs\`).
   - Kopier `localhost.crt` og `localhost.key` til WSL, f.eks. `~/.datasheet-tls/`.
   - I WSL: start compose (`docker compose -f deploy/docker-compose.yml up -d --build`), så
     `cd addin && DATASHEET_TLS_SERTIFIKAT=~/.datasheet-tls/localhost.crt DATASHEET_TLS_NOKKEL=~/.datasheet-tls/localhost.key npm run dev`.
   - Sjekk at `https://localhost:3000/taskpane.html` åpner i Edge på Windows uten advarsel.
2. **Sideload i Excel på Windows.**
   - `cd addin && node scripts/lag-manifest.mjs https://localhost:3000 dist/manifest.xml`.
   - Legg `manifest.xml` i en delt mappe og legg mappen inn som «Klarert tilleggskatalog» (Fil → Alternativer → Klareringssenter → Klarerte tilleggskataloger), eller bruk `npx office-addin-debugging start dist/manifest.xml desktop` fra Windows.
   - Åpne Excel → Hjem → Tillegg → Delt mappe → Datasheet.
   - Sjekk: knappen «Datasheet» på fanen Data åpner oppgaveruten; høyreklikk på en celle viser «Berik kolonne (Datasheet)»; innlogging med Keycloak (`saksbehandler`) i Office-dialogen; «Hent data» lager tabell på nytt ark; berik en fnr-kolonne; «Oppdater».
   - Noter alt som skiller seg fra nettleservarianten.
3. **Entra-appregistrering i en utviklertenant** (to registreringer):
   - **API** (`Datasheet API`): Expose an API → Application ID URI `api://<api-app-id>`, scope `Datasheet.Kjor` (admins and users). I manifestet: `requestedAccessTokenVersion: 2` (gamle manifestet: `accessTokenAcceptedVersion: 2`). Token configuration → Add groups claim → «Groups assigned to the application» (`groupMembershipClaims: ApplicationGroup`). Under Enterprise applications → Users and groups: tildel testgruppene. Lag to grupper (saksbehandlere og analytikere) med testbrukere.
   - **Tillegget** (`Datasheet tillegg`): Authentication → Add platform → Single-page application med redirect-URI-ene `brk-multihub://localhost:3000` (NAA) og `https://localhost:3000/taskpane.html` (sprettopp-reserve). API permissions → My APIs → Datasheet API → delegert `Datasheet.Kjor` → Grant admin consent.
   - **Verdiene:**
     - API-et: `DATASHEET_OIDC_ISSUER=https://login.microsoftonline.com/<tenant-id>/v2.0`, `DATASHEET_OIDC_AUDIENCE=<api-app-id>` (v2-tokens har klient-ID-en, ikke `api://`, som `aud`), `DATASHEET_OIDC_JWKS_URL=https://login.microsoftonline.com/<tenant-id>/discovery/v2.0/keys`, `DATASHEET_OIDC_BRUKER_ID_CLAIM=oid`.
     - Tillegget: `DATASHEET_PALOGGING=entra`, `DATASHEET_ENTRA_KLIENT_ID=<tillegg-app-id>`, `DATASHEET_ENTRA_AUTORITET=https://login.microsoftonline.com/<tenant-id>`, `DATASHEET_ENTRA_API_SCOPE=api://<api-app-id>/Datasheet.Kjor`.
     - Tilgang: legg gruppenes objekt-ID-er inn i `tilgang.ad_gruppe` for demospørringene (til admin-web finnes i fase 3: SQL mot metadatabasen eller `demosporringer` med nye gruppe-ID-er).
4. **Bytt fra Keycloak til Entra.**
   - I utvikling: endre `addin/public/oppsett.json` til `{"api": "http://localhost:8000", "palogging": "entra", "entra": {"klientId": "...", "autoritet": "...", "apiScope": "..."}}`, og sett API-variablene over i `deploy/.env` eller compose (eller start API-et lokalt med dem).
   - Med addin-web: sett `DATASHEET_PALOGGING=entra` og `DATASHEET_ENTRA_*` på `addin-web`. CSP-en åpner da for `login.microsoftonline.com` av seg selv.
   - Logg inn i Excel: første gang skal Excel bruke kontoen du er logget inn med (single sign-on, uten vindu) eller vise ett samtykkevindu. Sjekk `GET /api/v1/meg` (navn og grupper) og at revisjonsloggen har `oid` som `bruker_id`.
5. **Plan for Port 2.**
   - **Testbrukeren** får: Excel på Windows med tillegget sentralt utrullet eller sideloadet, en Entra-bruker i saksbehandlergruppen, og en arbeidsbok med 20 syntetiske fødselsnumre fra demo-varehuset (2 ugyldige og 2 tomme celler). Ingen opplæring utover én setning: «Finn virksomhetene stiftet i 2020 som er AS, og legg til navnet på personene i kolonne A.»
   - **Alex måler:** tid fra Excel er åpnet til første tabell er hentet; tid for berikelsen; antall feil eller spørsmål underveis; om brukeren forstår meldingene om ugyldige nøkler og «Ingen treff»; om «Oppdater» gir samme rader med ny `kjoring_id`; at alle kjøringene står i revisjonsloggen med formål og verifiseres som hel.
   - **Bestått når:** brukeren klarer begge oppgavene uten hjelp på under 5 minutter totalt, ingen data blir overskrevet, ugyldige nøkler er merket med grunn, hver kjøring er logget med riktig `bruker_id` (`oid`) og formål, og ingenting i tillegget krever at brukeren ser SQL eller databaseadresser.

### Test i ekte Excel 2026-12-11

Alex prøvde tillegget i Excel på Windows og admin-web i nettleseren.

**Dette virket:** sideloading, Keycloak-innlogging i Office-dialogen, «Hent data», berikelse fra oppgaveruten, «Oppdater», loggen, verifisering av begge kjedene, avvik og listen til godkjenning.

**Funn, og hva som ble rettet** (valgene står som V94–V105 under fase 3; rettelsene ligger på `fase-3-admin-styring`, som inneholder fase 2):

1. Høyreklikk «Berik kolonne (Datasheet)» gjorde ingenting, ingen melding og ingen kjøring i loggen. **Rettet, men årsaken er ikke bekreftet i Excel.** Den gamle handlingen leste bare markeringen og åpnet fanen; den kjørte aldri berikelsen. Ble ruten ikke startet (`null`), skjedde ingenting i det hele tatt, og meldinger kunne havne i en lukket rute. Nå åpner handlingen alltid oppgaveruten først, kjører berikelsen direkte når det er én berikelse og formål ikke mangler, og viser ellers fanen «Berik kolonne» med markeringen klar og en melding om hva som mangler. `event.completed()` kalles alltid. Manifestet (`ContextMenu`, `FunctionFile`, `SharedRuntime`) og `Office.actions.associate` ser riktige ut og er ikke endret. Se «Sjekk i Excel, runde 2».
2. Formålsfeltet var ikke synlig før knappen «Berik kolonne». **Rettet:** feltet står rett over kjøreknappen i hver fane, og knappen og feltet følger med nederst i ruten (`position: sticky`).
3. Beriket data fikk ingen overskrifter når markeringen startet i rad 1. **Rettet:** nye kolonner får alltid overskrift. Er raden over markeringen ikke ledig, spør tillegget «Sette inn en overskriftsrad?» (standardsvar ja). Hver overskrift får en merknad med spørringen og kjørings-ID-en.
4. Innliming rett under en hentet tabell utvidet tabellen, og «Oppdater» ville slettet det. **Rettet:** «Oppdater» sammenligner størrelsen med det som ble skrevet sist og advarer før noe kjøres eller erstattes. «Berik kolonne» på en markering i en Datasheet-tabell advarer om at «Oppdater» vil overskrive.
5. Parameterne som ble brukt, vistes ikke. **Rettet:** velger du en celle i en hentet tabell, viser oppgaveruten spørring, parametere (med datoer som dd.mm.åååå), formål, tid, antall rader og om svaret var avkortet. Samme opplysninger står som merknad på tabellens første overskrift.
6. `orgnr` ble skrevet som tall, og datoer (`stiftet`) som tekst. **Rettet:** nøkkelkolonner skrives som tekst, datoer som ekte Excel-datoer med format `dd.mm.åååå`. API-et sier fra om kolonnetyper i svaret (nytt felt `kolonnetyper`, bakoverkompatibelt).
7. Arknavn ble kuttet midt i et ord. **Rettet:** kuttes ved et ordskille (høyst 31 tegn) og gjøres unikt med « (2)».
8. «1 tomme celler». **Rettet** i tillegget og admin-web: alle tekster med tall har entall og flertall.
9–14 (admin-web): se «Rettelser etter Alex' test» under fase 3.

### Sjekk i Excel, runde 2 (2026-12-11)

**Før du begynner (én gang, her trengs terminalen):** demoen har fått to nye spørringer, og utkastet og versjonen til godkjenning har fått nye navn. Start miljøet fra tomme volumer: `docker compose -f deploy/docker-compose.yml down -v`, så `docker compose -f deploy/docker-compose.yml up -d --build`. Lag manifestet og last tillegget på nytt som sist. Etter dette trengs ingen terminal. Sjekklisten bruker bare data fra demoen og logger inn som `saksbehandler`. Den er ikke prøvd i ekte Excel; Playwright har prøvd samme flyt i nettleservarianten med falsk arbeidsbok.

Hvert steg er én handling. **Forventet** sier hva som skal skje. Tallene (64, 36, 5) kommer fra demodataene.

**Del 1: ny økt og formålsfeltet (punkt 4)**

1. Lukk Excel helt (alle vinduer).
2. Åpne Excel og en ny, tom arbeidsbok. **Forventet:** ett ark som heter «Ark1».
3. Klikk «Datasheet» på fanen Data. **Forventet:** oppgaveruten åpnes.
4. Trykk «Logg inn» og logg inn som `saksbehandler`. **Forventet:** «Innlogget som saksbehandler» og fanene «Hent data», «Berik kolonne» og «Oppdater».
5. Klikk fanen «Berik kolonne» i ruten. **Forventet:** feltet «Formål eller saksnummer» står der med en gang, og teksten sier «Fant ingen fødselsnumre, organisasjonsnumre eller kontonumre i A1:A1». Det finnes ingen knapp «Bruk markeringen» og ingen knapp «Berik kolonne» ennå.

**Del 2: hent personer (punkt 2 og 8)**

6. Klikk fanen «Hent data».
7. Velg «Personer på et poststed» i listen «Spørring».
8. Skriv `Sørli` i feltet «Poststed, f.eks. Sørli».
9. La feltet «Bare personer født etter denne datoen» stå tomt.
10. Skriv `Sjekk 1` i feltet «Formål eller saksnummer».
11. Trykk «Hent data». **Forventet:** et nytt ark «Personer på et poststed» med 64 rader og kolonnene fnr, fornavn, etternavn, fodselsdato, adresse, postnr og poststed. Meldingen sier «Hentet 64 rader til arket «Personer på et poststed»».
12. Klikk celle B3 på det nye arket. **Forventet:** meldingen forsvinner. Boksen «Hentet med Datasheet: «Personer på et poststed»» står øverst med «Poststed, f.eks. Sørli: Sørli», «Formål: Sjekk 1» og «64 rader». Datoparameteren står ikke der, fordi du lot den stå tom.
13. Skriv `01.01.1980` i «Bare personer født etter denne datoen» (fanen «Hent data»).
14. Trykk «Hent data». **Forventet:** arket «Personer på et poststed (2)» med 36 rader og meldingen «Hentet 36 rader til arket «Personer på et poststed (2)»».
15. Klikk fanen «Oppdater». **Forventet:** meldingen forsvinner. Boksen «Hentet med Datasheet» står øverst. Under forklaringsteksten står **ingen** linje som gjentar spørring, tid og formål. Knappen «Oppdater tabellen» er der.
16. Klikk fanen «Hent data».
17. Trykk «Hent data». **Forventet:** arket «Personer på et poststed (3)» og en melding om at svaret er hentet.
18. Klikk en annen celle på arket. **Forventet:** meldingen forsvinner.

**Del 3: «Berik kolonne» leser markeringen selv, og ingen statuskolonne når alle har treff (punkt 3, 6)**

19. Gå til arket «Personer på et poststed».
20. Marker A1:A6 (overskriften `fnr` og fem fødselsnumre).
21. Trykk Ctrl+C.
22. Gå til Ark1 og klikk A1.
23. Trykk Ctrl+V.
24. Marker A1:A6 på Ark1.
25. Klikk fanen «Berik kolonne». Ikke trykk noe mer. **Forventet:** «Fant 5 fødselsnumre i A1:A6, første rad er overskrift». Listen «Berikelse» viser «Person fra fødselsnummer». Knappen «Berik kolonne» er synlig. Feltet «Formål eller saksnummer» har `Sjekk 1` fra før.
26. Marker A1:A3 på Ark1. **Forventet:** uten at du trykker noe i ruten står det «Fant 2 fødselsnumre i A1:A3, første rad er overskrift».
27. Marker A1:A6 på Ark1. **Forventet:** «Fant 5 fødselsnumre i A1:A6 …».
28. Trykk «Berik kolonne» (knappen i ruten). **Forventet:** meldingen «Kolonnen er beriket» med «5 med treff» og en kjørings-ID. B1:G1 har fornavn, etternavn, fodselsdato, adresse, postnr og poststed, og B2:G6 er fylt ut. A1 står uendret som `fnr`. Det finnes **ingen** kolonne «Datasheet-status», fordi alle fem fikk ett treff.
29. Klikk celle E10. **Forventet:** meldingen «Kolonnen er beriket» forsvinner.

**Del 4: spørsmålet om overskriftsrad, med tekstfelt (punkt 5 og 2)**

30. Lag et nytt, tomt ark (+ nederst).
31. Gå til arket «Personer på et poststed».
32. Marker A2:A6 (fem fødselsnumre, uten overskrift).
33. Trykk Ctrl+C.
34. Gå til det nye arket og klikk A1.
35. Trykk Ctrl+V. Nøklene står nå i A1:A5, uten ledig rad over.
36. Marker A1:A5. **Forventet:** ruten sier «Fant 5 fødselsnumre i A1:A5», uten «første rad er overskrift».
37. Trykk «Berik kolonne» i ruten. **Forventet:** spørsmålet «Det er ingen ledig rad over markeringen til overskriftene på de nye kolonnene. Sette inn en overskriftsrad?» med feltet «Overskrift på kolonnen med nøklene» fylt ut med `Fødselsnummer`. Knappen «Sett inn rad» har fokus.
38. La spørsmålet stå, og klikk celle H20 på arket. **Forventet:** spørsmålet og meldingen «Beriker …» står fortsatt (de skjules ikke mens et spørsmål venter).
39. Skriv `Personnummer` i feltet «Overskrift på kolonnen med nøklene».
40. Trykk «Sett inn rad». **Forventet:** en ny rad 1. A1 har `Personnummer`, B1:G1 har fornavn … poststed, og fødselsnumrene står i A2:A6 med verdier i B2:G6. Meldingen sier «5 med treff», «Det er satt inn en overskriftsrad over markeringen.» og ««Personnummer» er skrevet som overskrift over nøklene.» Ingen kolonne «Datasheet-status».

**Del 5: raden over brukes, og ingenting overskrives (punkt 5)**

41. Lag et nytt, tomt ark.
42. Gå til arket «Personer på et poststed», marker A2:A6 og trykk Ctrl+C.
43. Gå til det nye arket og klikk A3.
44. Trykk Ctrl+V. Nøklene står i A3:A7, og rad 1 og 2 er tomme.
45. Marker A3:A7. **Forventet:** «Fant 5 fødselsnumre i A3:A7».
46. Trykk «Berik kolonne». **Forventet:** ingen spørsmål. A2 har `Fødselsnummer`, B2:G2 har fornavn … poststed, og B3:G7 er fylt ut.
47. Lag et nytt, tomt ark.
48. Skriv `Mitt notat` i A2.
49. Klikk A3.
50. Trykk Ctrl+V (nøklene fra steg 42 ligger fortsatt på utklippstavlen). Nøklene står i A3:A7.
51. Marker A3:A7.
52. Trykk «Berik kolonne». **Forventet:** ingen spørsmål. A2 står uendret som `Mitt notat`. B2:G2 har fornavn … poststed.

**Del 6: orgnr med én rad per nøkkel (punkt 3 og 6)**

53. Klikk fanen «Hent data» og velg «Virksomheter stiftet i en periode».
54. Skriv `01.01.2020` i «Stiftet fra og med».
55. Skriv `31.12.2020` i «Stiftet til og med». La orgform stå tomt.
56. Trykk «Hent data». **Forventet:** arket «Virksomheter stiftet i en» med 5 rader. A1 er `orgnr`.
57. Marker A1:A6 på det arket og trykk Ctrl+C.
58. Lag et nytt, tomt ark og klikk A1.
59. Trykk Ctrl+V.
60. Marker A1:A6.
61. Klikk fanen «Berik kolonne». **Forventet:** «Fant 5 organisasjonsnumre i A1:A6, første rad er overskrift». Listen «Berikelse» har to valg: «Kontoer for organisasjonsnummer» og «Virksomhet fra organisasjonsnummer».
62. Velg «Virksomhet fra organisasjonsnummer» i listen «Berikelse».
63. Trykk «Berik kolonne». Formål trengs ikke for denne berikelsen. **Forventet:** «5 med treff», og ingen «N treff», «uten treff» eller «flere treff». B1:E1 har navn, orgform, bransje og poststed. Ingen kolonne «Datasheet-status».

**Del 7: høyreklikk på fnr**

64. Lag et nytt, tomt ark.
65. Gå til arket «Personer på et poststed», marker A1:A6 og trykk Ctrl+C.
66. Gå til det nye arket og klikk A1.
67. Trykk Ctrl+V.
68. Marker A1:A6.
69. Klikk fanen «Berik kolonne» i ruten og tøm feltet «Formål eller saksnummer».
70. Lukk oppgaveruten.
71. Høyreklikk i markeringen og velg «Berik kolonne (Datasheet)». **Forventet:** ruten åpnes på fanen «Berik kolonne», «Fant 5 fødselsnumre i A1:A6» står der, meldingen sier «Formål mangler», og markøren står i feltet «Formål eller saksnummer». Ingenting er skrevet i arket.
72. Skriv `Sjekk 2` i feltet «Formål eller saksnummer».
73. Høyreklikk i den samme markeringen (A1:A6) og velg «Berik kolonne (Datasheet)». **Forventet:** «Kolonnen er beriket», «5 med treff» og en kjørings-ID. B1:G6 er fylt ut. Excel viser ikke at Datasheet jobber mens ruten venter.

**Del 8: høyreklikk på orgnr**

74. Lag et nytt, tomt ark.
75. Gå til arket «Virksomheter stiftet i en», marker A1:A6 og trykk Ctrl+C.
76. Gå til det nye arket og klikk A1.
77. Trykk Ctrl+V.
78. Marker A1:A6.
79. Høyreklikk i markeringen og velg «Berik kolonne (Datasheet)». **Forventet:** ruten står på fanen «Berik kolonne» med «Fant 5 organisasjonsnumre i A1:A6» og meldingen «Velg berikelse» (det finnes to). Ingenting er skrevet i arket.
80. Velg «Virksomhet fra organisasjonsnummer» i listen «Berikelse».
81. Trykk «Berik kolonne». **Forventet:** «5 med treff», og B1:E1 har navn, orgform, bransje og poststed.

**Hvis noe ikke skjer:** noter stegnummeret og hva du så. Skjer det ingenting ved høyreklikk, åpner knappen «Datasheet» på fanen Data ruten? (Da er det manifestet eller `Office.actions.associate`.) Grønne trekanter («Tall lagret som tekst») i nøkkelkolonnene er kjent og kan ikke fjernes fra tillegget (V114).

### Sjekk i Excel, runde 3: oppgaveruten husker berikelsen (2026-12-11)

Ingen terminal. Bruk orgnr fra «Virksomheter stiftet i en periode» (2020 gir 5), og logg inn som `saksbehandler` i en ny økt.

1. Hent «Virksomheter stiftet i en periode» (01.01.2020–31.12.2020), kopier A1:A6 til et nytt ark (A1) og marker A1:A6.
2. Høyreklikk og velg «Berik kolonne (Datasheet)». **Forventet:** meldingen «Velg berikelse».
3. Velg «Virksomhet fra organisasjonsnummer» i listen «Berikelse». Marker en tom celle, og marker så A1:A6 igjen. **Forventet:** «Virksomhet fra organisasjonsnummer» står valgt, ikke den første i listen.
4. Trykk «Berik kolonne». **Forventet:** meldingen sier «Beriket med «Virksomhet fra organisasjonsnummer»», og B1:E1 har navn, orgform, bransje og poststed.
5. Kopier A1:A6 til et nytt ark, marker dem, høyreklikk og velg «Berik kolonne (Datasheet)». **Forventet:** den samme berikelsen kjøres direkte, og meldingen nevner den ved navn.
6. Trykk «Logg ut», logg inn igjen, marker A1:A6 og høyreklikk igjen. **Forventet:** «Velg berikelse» er tilbake.
7. Marker B til E (de nye kolonnene) og trykk Delete. Berik A1:A6 på nytt, og hold musen over B1. **Forventet:** merknaden har den nye kjørings-ID-en (den fra meldingen i ruten), og ruten sier ikke at merknader mangler.

### Status 2026-12-11

**Git og CI.** Repoet er pushet til det private GitHub-repoet `alexD1990/datasheet`, med alle branchene. `fase-2-excel-tillegg`, `fase-3-admin-styring`, `rett-ci`, `fase-3-brukeropplevelse` og `husk-berikelse` er merget til `main`. CI er grønn på GitHub: ruff, pytest mot Postgres 16.11 og 17.7, tillegget, admin-web, røyktest og Playwright med docker compose, og bygging av bildene. Første kjøring feilet på pytest (Databricks-driveren manglet i CI, og én test var avhengig av miljøet); rettet i `rett-ci` (V106–V108).

**Testene i ekte Excel** (Windows, sideloadet, Keycloak-innlogging), alle utført av Alex:

- **Runde 1** (etter V94–V105): høyreklikk med og uten formål, med og uten overskrift i markeringen, formålsfeltet over knappen, overskrifter og merknader, parametere i ruten, orgnr som tekst og datoer som datoer, arknavn kuttet ved ordskille, entall og flertall, og advarselen i «Oppdater» etter innliming under tabellen. Alt virket. Høyreklikk er dermed bekreftet i Excel; den opprinnelige årsaken til at det ikke virket, er ikke kjent, men rettelsen virker. Ingen melding om at Datasheet jobber mens ruten venter på svar.
- **Runde 2** (V109–V117): gamle meldinger skjules ved ny markering og fanebytte, «Berik kolonne» leser markeringen selv (også når den flytter seg), formålsfeltet vises med en gang, feltet for overskrift på nøkkelkolonnen, statuskolonnen bare når noe har status, «Oppdater» uten gjentatt linje, demoen uten terminal («Personer på et poststed» og «Virksomhet fra organisasjonsnummer»), høyreklikk på både fnr og orgnr («Velg berikelse» ved to berikelser). Alt virket.
- **Runde 3** (V118, V119): husket berikelse kjøres direkte ved neste høyreklikk og nevnes ved navn, utlogging glemmer valget, og merknaden på overskriftene erstattes når kolonnene er tømt og beriket på nytt (samme kjørings-ID i merknaden som i ruten). Alt virket. Feilen med gamle merknader ble funnet i denne runden og rettet i V119 før merge.

**Fortsatt ikke verifisert:** innlogging mot ekte Entra ID (NAA og MSAL), Databricks mot et ekte arbeidsområde, Excel på Mac og på nettet, ytelse med store svar, og kjøring uten nett etter rettelsene i fase 3.

### Oppsummering

Fase 2, delen uten Alex, er ferdig på `fase-2-excel-tillegg` (ikke merget, ikke pushet). Tillegget har «Hent data» med parameterskjema, «Berik kolonne» fra oppgaveruten og høyreklikk, og «Oppdater». All Excel-kode ligger bak `ExcelFlate`, all pålogging bak `Palogging` (Keycloak testet ende til ende, Entra med falske svar). addin-web bygger tillegget selv og lager oppsett, manifest og CSP fra miljøet. API-et har fått CORS og `GET /api/v1/katalog/{id}`.

Porten for økten: ruff er grønn. pytest gir 408 bestått og 3 hoppet over (Databricks) mot både Postgres 17 og 16. ESLint, `tsc` og Vitest (46 tester) er grønne. Playwright (3 tester) går gjennom mot compose: saksbehandler henter data med parameterskjema, beriker en fnr-kolonne med en ugyldig nøkkel og en tom celle, får spørsmål før noe flyttes, og oppdaterer tabellen; manglende formål stoppes; analytiker ser ingen av saksbehandlernes spørringer. Røyktesten går gjennom fra tomme volumer, nå med sjekk av oppgaverute, manifest, oppsett og CSP. Uten nett starter API-et og addin-web og serverer tillegget og manifestet. `office-addin-manifest validate` sier at manifestet er gyldig. **Port 2 er ikke oppfylt.**

## Fase 3 – Admin og styring

Status: ferdig. Merget til `main` etter fase 2 og pushet 2026-12-11, sammen med rettelsene (`rett-ci`, `fase-3-brukeropplevelse` og `husk-berikelse`). CI er grønn på GitHub. Linjene under om at noe ikke er merget, pushet eller kjørt på GitHub, er skrevet før det og gjelder ikke lenger.

### Plan

Roller fra oppsettet (`DATASHEET_ANALYTIKER_GRUPPER`, `DATASHEET_DATAANSVARLIG_GRUPPER`, `DATASHEET_STYRING_GRUPPER`); hvert endepunkt krever en rolle, ellers 403. Ingen oppslag ut av sonen: gruppenavn skrives inn av dataansvarlig. Admin-web i `admin/`, servert av API-bildet under `/admin/`.

- [x] Migrering `0005`: visningsnavn på tilgang, testmerke i `kjoring` (hash-versjon 3), `godkjenning` (bare tillegg), `styringslogg` (bare tillegg, hash-kjede), `avvik` utvidet, `overvaket_nokkel`; rettigheter for `datasheet_api`
- [x] Roller i oppsettet, `/meg` med roller, 403 uten rolle
- [x] API: utkast (opprett, endre, ny versjon fra eksisterende) med SQL-, parameter- og nøkkeltypekontroll
- [x] API: godkjenningsflyt (send, godkjenn, avvis med begrunnelse, trekk tilbake, trekk publisert) med norske feilmeldinger
- [x] API: tilganger med gruppe-ID, visningsnavn, formålskrav og radgrense
- [x] API: testkjøring med lav radgrense, logget og merket som test; advarsel ved flere rader per nøkkel (B19)
- [x] API: styringslogg, logg med søk og filter, CSV-eksport uten formelinjeksjon, verifisering av begge kjedene
- [x] API: statistikk per spørring, bruker og uke
- [x] API: avviksregler (mange oppslag, utenfor arbeidstid, overvåkede nøkler, mange avviste), behandling
- [x] Demodata: utkast, versjon til godkjenning, avvik
- [x] Admin-web: Vite, TypeScript, CodeMirror 6, pålogging fra tillegget; sider for analytiker og dataansvarlig; servert av API-bildet
- [x] Playwright: hele løpet (analytiker → dataansvarlig → saksbehandler → logg, CSV, verifisering, avvik), egen godkjenning nektes, saksbehandler nektes, styringssøk logget
- [x] Røyktest og CI for admin-web
- [x] Porten: ruff, pytest (16 og 17), eslint, tsc, vitest, playwright, røyktest fra tomme volumer, uten nett
- [x] Dokumentasjon: valg, utkast, avvik, ikke verifisert, se på først

### Valg tatt underveis

- V75 – Testkjøringer står i `kjoring` med `test = true`, i samme hash-kjede. `test` er med i hashen fra hash-versjon 3; rader med versjon 2 verifiseres som før og flagges hvis de har `test = true`. Alternativer: egen tabell for testkjøringer. Hvorfor: testkjøringer skal være like vanskelige å skjule som andre kjøringer, og de skal finnes i det samme søket. Bør bli beslutning: nei
- V76 – Godkjenningshendelsene (sendt, trukket tilbake, godkjent, avvist, trukket) står i en egen tabell `godkjenning` som bare får nye rader, med begrunnelse og foreslåtte grupper. Statusen står fortsatt på `sporring_versjon`. Alternativer: kolonner på versjonen. Hvorfor: en versjon kan sendes, trekkes tilbake og sendes igjen; historikken skal ikke kunne skrives om. Bør bli beslutning: nei
- V77 – Én åpen versjon (utkast eller til godkjenning) per spørring. «Ny versjon» kopierer den siste. Alternativer: flere utkast samtidig. Hvorfor: enklere godkjenning, og ingen konflikt om hvilken versjon som skal publiseres. Bør bli beslutning: nei
- V78 – Fireøyneprinsippet: databasen avviser at noen godkjenner en versjon de har laget selv (triggeren fra fase 1), også om de har begge rollene. API-et gir 403 med «Du kan ikke godkjenne en versjon du har laget selv (fireøyneprinsippet)». Bør bli beslutning: nei
- V79 – Roller: `AdminLeser` (analytiker eller dataansvarlig) kan lese spørringer og testkjøre, så dataansvarlig kan testkjøre i godkjenningen. Avvik kan leses av styring og dataansvarlig, men bare dataansvarlig kan behandle dem og endre overvåkede nøkler. Bør bli beslutning: nei
- V80 – Testkjøring krever ikke tilgang, men dataklassen må være godkjent for kanalen (B12). Radgrensen er `DATASHEET_TEST_MAKS_RADER` (20). Formålet er «Testkjøring i admin-web» om ikke noe annet er gitt. En SQL som ikke består kontrollen, gir 400 med grunnen. Bør bli beslutning: nei
- V81 – Avviksreglene kjøres i API-et rett etter hver vanlig kjøring (kroken `Kjoremotor.etter_kjoring`), ikke som en jobb. Testkjøringer gir aldri avvik. En feil i reglene logges og stopper aldri kjøringen. Hver regel gir høyst ett avvik per kjøring; «mange oppslag» og «mange avviste» meldes én gang per vindu og bruker. Alternativer: periodisk jobb. Hvorfor: avviket finnes med en gang, det trengs ingen planlegger i sikker sone, og reglene ser nøyaktig raden som ble skrevet. Bør bli beslutning: ja (B21)
- V82 – Overvåkede nøkler (f.eks. ansatte) lagres som HMAC av den normaliserte nøkkelen med loggnøkkelen, aldri i klartekst. Alternativer: klartekst; egen nøkkel. Hvorfor: den som leser metadatabasen, skal ikke se hvem som står på listen. Bør bli beslutning: ja (B22)
- V83 – Styringsloggen har sin egen hash-kjede med samme HMAC-nøkkel, sin egen advisory lock og `"kjede": "styringslogg"` i hashen. Raden skrives før svaret gis. Detaljene er filteret som ble brukt, også et fødselsnummer det ble søkt på. `/styring/logg/verifiser` sjekker begge kjedene. Alternativer: skrive styringssøk i `kjoring`. Hvorfor: styring er ikke kjøring av spørringer, og kjedene skal kunne verifiseres hver for seg. Bør bli beslutning: ja (B23)
- V84 – CSV-eksport: semikolon, UTF-8 med BOM (Excel), tid i kundens tidssone, høyst 100 000 rader. Celler som starter med `=`, `+`, `-`, `@`, tabulator eller vognretur, får en apostrof foran. Bør bli beslutning: nei
- V85 – Søk på nøkkel i loggen finner nøkkelen både i `nokler` og i parameterverdier, og prøver alle nøkkeltypene (så «010180 12345» finner det normaliserte fnr-et). Bør bli beslutning: nei
- V86 – Statistikk: ISO-uke i kundens tidssone, uten testkjøringer, standard de siste tolv ukene. Bør bli beslutning: nei
- V87 – Admin-web importerer påloggingen direkte fra `addin/src` (aliaset `@tillegg`), i stedet for å kopiere den. `@azure/msal-browser` hentes fra `admin/node_modules`. Docker-steget kopierer `addin/src` inn. Alternativer: kopi; felles pakke. Hvorfor: én kode å rette; en felles pakke er mer oppsett enn det er verdt nå. Bør bli beslutning: nei
- V88 – API-et serverer admin-web med `StaticFiles` under `/admin/` når `DATASHEET_ADMIN_MAPPE` er satt (satt i bildet). `/admin/oppsett.json` lages fra `DATASHEET_ADMIN_*`, med API-adressen nettleseren brukte. CSP: `script-src 'self'`, `style-src 'self' 'unsafe-inline'` (CodeMirror legger inn `<style>`), `connect-src 'self'` + identitetsleverandøren, `frame-ancestors 'none'`. Uten mappen finnes ikke `/admin` (tester og utvikling). Bør bli beslutning: nei
- V89 – Egen Keycloak-klient `datasheet-admin` (localhost:8000/admin og Vite på 3100). `datasheet-addin` har ikke lenger port 8000. Bør bli beslutning: nei
- V90 – «Gi de foreslåtte gruppene tilgang» ved godkjenning gjøres av admin-web som egne kall etter godkjenningen (formål kreves, 1000 rader). Alternativer: i samme transaksjon som godkjenningen. Hvorfor: holder godkjenningen enkel; går et tilgangskall galt, ser dataansvarlig det på siden og kan legge til gruppen der. Bør bli beslutning: nei
- V91 – Admin-web bruker ruting med `#/…` og har tokenet bare i minnet. Etter en ny lasting må man trykke «Logg inn» igjen (Keycloak-økten gjør det til ett klikk). Bør bli beslutning: nei
- V92 – Demodataene lager avvik ved å kjøre gjennom kjøremotoren med loggnøkkelen, som ekte kjøringer. Tjenesten `demosporringer` får derfor `DATASHEET_LOGG_HMAC_NOKKEL` og koblingen til varehuset. Bør bli beslutning: nei
- V93 – Porttesten trekker spørringen den lager, til slutt, så tilleggstestene ser den samme katalogen uansett rekkefølge. Bør bli beslutning: nei

#### Rettelser etter Alex' test i Excel og admin-web (2026-12-11)

Valgene under er tatt uten å spørre (på instruks) og kan endres. Ingen av dem rører de ufravikelige reglene.

- V94 – Høyreklikk «Berik kolonne»: handlingen (`src/meny.ts`) åpner alltid oppgaveruten først (`Office.addin.showAsTaskpane`), viser «Leser markeringen …», og kjører berikelsen direkte når det er nøyaktig én berikelse for nøkkeltypen og formål ikke mangler. Er det flere berikelser, mangler formål, er det ingen nøkler eller brukeren ikke er logget inn, står fanen «Berik kolonne» klar og ruten sier hva som mangler. Feil vises i ruten, og «opptatt» gir en melding i stedet for å gjøre ingenting. `event.completed()` kalles én gang, **så snart ruten er åpnet og berikelsen er startet**, ikke når brukeren har svart på et spørsmål i ruten (da ville Excel vist at Datasheet jobber mens ruten venter). Berikelsen fortsetter i den delte kjøretiden. `completed()` kalles også når ruten ikke starter eller noe feiler, og aldri mer enn én gang (`registrerHandlinger` i `src/meny.ts`; rutens `berikFraMeny` får en `startet`-funksjon). Alternativer: la menyen bare åpne fanen (slik den gjorde). Hvorfor: ekte Excel viste at «bare åpne fanen» føles som at ingenting skjer. Bør bli beslutning: nei
- V95 – Formålsfeltet er ett element som flyttes til toppen av `.handling` i den aktive fanen (rett over kjøreknappen) og står `position: sticky` nederst i ruten. Feltet vises i alle faner, også når spørringen ikke krever formål; teksten under sier «Må fylles ut» eller «Valgfritt». Avvik fra oppgaven («når spørringen krever formål»): et valgfritt formål er fortsatt nyttig i loggen, og en skjult verdi fra en annen sak kunne ellers bli sendt med eller mistes. Bør bli beslutning: nei
- V96 – Overskrifter ved berikelse: markeringen har overskrift → den brukes. Ellers brukes raden over hvis den er tom i de nye kolonnene. Ellers spør tillegget «Sette inn en overskriftsrad?» (standard ja, hele raden settes inn og alt under flyttes ned). Svarer brukeren nei, avbrytes berikelsen uten at noe er skrevet (kjøringen er da gjort og logget): nye kolonner skal alltid ha overskrift. Hver overskrift får en merknad «Fra «spørring» / Kjørings-ID» (notes i ExcelApi 1.18, ellers kommentarer 1.10, ellers ingen, og meldingen sier fra). Statuskolonnen får ingen merknad. Alternativer: sette inn raden uten å spørre; skrive uten overskrift ved nei. Se B19 (rader for treff settes aldri inn) og utkastet B24 (én overskriftsrad og nye kolonner, bare etter spørsmål). Bør bli beslutning: ja (B24)
- V97 – Metadataene ved en hentet tabell har tre valgfrie felt: `antallRader`, `avkortet` og `skrevet` (størrelsen med overskrift da tabellen ble skrevet). Versjon 1 er uendret, så eldre tabeller leses som før og hopper over størrelsessjekken. «Oppdater» sammenligner størrelsen før kjøringen og spør «Erstatte tabellen?»; «Avbryt» kjører ikke noe. Opplysninger om tabellen vises når markeringen flytter seg (`DocumentSelectionChanged` via `ExcelFlate.vedMarkeringEndret`, med 150 ms forsinkelse) og som merknad på tabellens første overskrift. «Berik» på en markering i en Datasheet-tabell advarer i ruten og spør før noe skrives. Bør bli beslutning: nei
- V98 – Kolonnetyper: `POST /api/v1/kjor` og `/berik` gir `kolonnetyper` (liste, én per kolonne: `tekst`, `tall`, `dato`, `tidspunkt` eller `boolsk`), utledet i API-et av verdiene (første verdi som ikke er tom) og ikke av driveren, så den er lik på alle koblinger. Feltet er nytt i v1 og eldre klienter ignorerer det. Tillegget skriver `dato` som Excel-dagnummer med format `dd.mm.yyyy` (Excel viser dd.mm.åååå på norsk) og `tidspunkt` med `dd.mm.yyyy hh:mm`. Nøkkelkolonner blir tekst: navnet har fnr, orgnr, kontonr, nokkel (eller fodselsnummer, organisasjonsnummer, kontonummer, personnummer), eller alle verdiene er tekst med bare sifre og samme lengde (minst 4). Tall i en nøkkelkolonne gjøres om til tekst før skriving. Uten `kolonnetyper` (gammelt API) gjelder den gamle regelen. Alternativer: sende databasetyper fra driveren; la klienten gjette fra verdiene. Hvorfor: Databricks og Postgres har ulike typenavn, og klienten kan ikke se forskjell på en dato og en tekst som ligner. Bør bli beslutning: nei
- V99 – Arknavn: kuttes ved siste mellomrom innenfor 31 tegn («Virksomheter stiftet i en»), og gjøres unikt med « (2)» der også dette kuttes ved et ordskille. Et enkelt langt ord kuttes der det må. Bør bli beslutning: nei
- V100 – Entall og flertall: én hjelper `antall(n, entall, flertall)` i tillegget (`src/tekst.ts`) og i admin-web (`src/dom.ts`). 0 er flertall. Alle tekster som setter inn et tall, går gjennom den eller har egne grener. Bør bli beslutning: nei
- V101 – «v5 til godkjenning» (punkt 13): feilen lå i `api/app/admin.py`, ikke i `katalog.py` og ikke i demoskriptet. `GET /admin/sporringer` ga `max(v.id)` (radens ID i `sporring_versjon`) for `til_godkjenning` og `utkast`, mens `publisert_versjon` ga `max(v.versjon)`. Admin-web viste ID-en som «v5». `katalog.py` teller versjoner riktig per spørring (`coalesce(max(versjon), 0) + 1`). Rettet til `max(v.versjon)`, med test (`test_versjonsnummeret_i_oversikten_er_per_sporring`). Feltene heter fortsatt `til_godkjenning` og `utkast`, men innholdet er nå versjonsnummeret; ingen klient brukte det som en ID. Bør bli beslutning: nei
- V102 – Avviksteksten lages i API-et og lagres i `avvik.beskrivelse`: «Minst N oppslag i løpet av M minutter.», «Minst N avviste forsøk i løpet av en time.» og «Oppslag på 1 nøkkel / N nøkler fra listen / listene …». Avvik som er lagret før endringen, beholder den gamle teksten. Kjørings-ID i avvik lenker til `#/logg/<kjoring_id>` for dem som har rollen styring (andre ser bare ID-en); `GET /styring/logg` og `/logg.csv` har et nytt, valgfritt filter `kjoring_id`, og loggsiden viser «Viser bare kjøringen … Vis alle». Bør bli beslutning: nei
- V103 – Brukere i admin-web vises med navn, og ID-en står som verktøytips («Bruker-ID: …»; punktert understreking). Mangler navnet, vises ID-en. Grupper beholder «Navn (gruppe-ID)», fordi gruppe-ID-en er det dataansvarlig må kjenne igjen. Tomme verdier i parameterlisten og styringsloggen vises som «–». Bør bli beslutning: nei
- V104 – Verifiseringsteksten sier at antall rader og siste hash bør noteres utenfor databasen, og hvorfor (fjernes de siste radene, er kjeden fortsatt hel), og at et automatisk kontrollpunkt (B15) kommer senere. Teksten må byttes når B15 er bygd i fase 4. Bør bli beslutning: nei
- V105 – Demoskriptet gir alle kjøringer formålet «Demo: …», også de to avviste forsøkene. De avvises nå fordi de har tre nøkler når grensen er to (`maks_nokler=2` i skriptets egne innstillinger), ikke fordi formål mangler. En statisk test (`test_demo.py`) sjekker at hver `kjor`-kall i skriptet har et formål som starter med «Demo:». Eksisterende demodata i et volum endres ikke (skriptet hopper over når avvik finnes); bruk tomme volumer. Bør bli beslutning: nei
- V106 – CI feilet i «ruff og pytest» (Postgres 16.11): 462 bestått, 5 feilet. Fire tester i `test_koblinger.py` trenger Databricks-driveren, som ligger under `[project.optional-dependencies]`, mens CI kjørte `uv sync --frozen`. API-bildet har driveren (V39; `requirements.lock` er eksportert med `--extra databricks`, og `api/Dockerfile` installerer den filen). CI installerer nå det samme: `uv sync --frozen --all-extras`. Feilen er gjenskapt lokalt med `uv sync --frozen` uten extras (4 feilet, 463 bestått).
- V107 – Den femte feilen var `test_oppsett.py::test_nokkelen_vises_ikke`, som kalte `lag_app()` uten JWKS-oppsett og bare virket når miljøet var lastet (se testtallene over, som kalte den «ingen rettelse nødvendig»; det var feil). `DATASHEET_OIDC_JWKS_URL` ligger nå i `GRUNNOPPSETT`, og fiksturen `miljo` fjerner alle `DATASHEET_*`- og `DATABRICKS_*`-variabler før den setter sine egne. Ingen endring i CI for dette.
- V108 – Resten av testene er gått gjennom (miljøvariabler, `importorskip`, pakker bare i lokal `.venv`) og kjørt som CI gjør: `uv sync --frozen --all-extras`, ren shell uten `DATASHEET_*`/`DATABRICKS_*`, bare `DATASHEET_TEST_METADATA_URL` og `DATASHEET_TEST_VAREHUS_URL` (egen env-fil, ikke `.env.example`). Fant ingen flere avhengigheter: 467 bestått og 3 hoppet over (Databricks) mot Postgres 16.11 (egne containere på port 5454 og 5455, fjernet etterpå) og mot Postgres 17 (compose). Regelen er skrevet inn i CLAUDE.md under «Konvensjoner».

Punktene fra oppgaven:

- [x] 1 Høyreklikk «Berik kolonne» (V94). Kan ikke prøves i ekte Excel; se «Sjekk i Excel, runde 2» under fase 2.
- [x] 2 Formålsfeltet over kjøreknappen (V95)
- [x] 3 Overskrifter og merknader (V96)
- [x] 4 Innliming under tabellen og «Berik» i Datasheet-tabell (V97)
- [x] 5 Parametere som ble brukt (V97)
- [x] 6 Typer i Excel (V98)
- [x] 7 Arknavn (V99)
- [x] 8 Grammatikk (V100)
- [x] 9 `null` som «–» (V103)
- [x] 10 Brukere med navn og ID som verktøytips (V103)
- [x] 11 Avvik: entall, norsk tekst, lenke til kjøringen (V102)
- [x] 12 Verifiseringsteksten (V104)
- [x] 13 «v5 til godkjenning» (V101)
- [x] 14 Demokjøringer med «Demo:» (V105)

Testtall (2026-12-11, etter høyreklikk-rettelsen i V94):

- ruff (check og format), eslint og tsc (tillegget og admin-web): grønt.
- pytest: 467 bestått og 3 hoppet over (Databricks), mot både Postgres 17 (compose) og Postgres 16.11 (egne containere på port 5444 og 5445, fjernet etterpå). Kommandoen var `uv run --env-file .env.example pytest`; for 16 i tillegg `--env-file` med `DATASHEET_TEST_*` til 16-containerne.
- `test_oppsett.py::test_nokkelen_vises_ikke` er grønn når miljøet er lastet med `--env-file .env.example`. Den feilet tidligere bare fordi pytest ble kjørt uten miljøet (JWKS-oppsettet mangler da). Ingen rettelse nødvendig.
- Vitest: tillegget 68 (to nye tester for `completed()` før et ubesvart spørsmål, og for ett enkelt `completed()` ved feil etter start), admin-web 16.
- Playwright mot compose fra tomme volumer: tillegget 8 av 8, admin-web 3 av 3.
- Uten nett (`uten-nett.yml`, tomme volumer, bildene bygd på nytt): alle tjenester friske, `/api/v1/helse` svarer ok fra innsiden av API-containeren, og et kall ut gir «Network is unreachable».

Ikke kjørt: **`bash deploy/roykttest.sh`**. Kommandoen ble avvist i økten (ingen kunne godkjenne den), også i en annen form. Kjør den før merging: `bash deploy/roykttest.sh` fra tomme volumer. Røyktestens egne sjekker (roller, CSP, avvisning uten nøkkel til hash-kjeden) er derfor ikke gjentatt etter rettelsene. Stegene den dekker (kjøring, berikelse, nekting, hel logg) er dekket av pytest og Playwright over.

#### Rettelser etter Alex' andre test i Excel (2026-12-11, branch `fase-3-brukeropplevelse`)

Alex testet tillegget i ekte Excel. Alt virket, men flere ting var uklare for brukeren, og demoen kunne ikke prøves uten terminalen. Port 2 (en ekte saksbehandler uten hjelp) krever at dette er rettet. Valgene under er tatt uten å spørre (på instruks) og kan endres. Ingen av dem rører de ufravikelige reglene. Branchen er laget fra `main` (som har fase 3), ikke merget, ikke pushet.

Plan (punktene fra oppgaven): A beslutningene B21–B24 flyttes; B oppgaveruten (punkt 2–8); C demoen (punkt 9); D tester, dokumentasjon og ny sjekkliste (punkt 10–12).

- [x] 1 B21–B24 flyttet til `docs/beslutninger.md`, datert 2026-12-11
- [x] 2 Gamle meldinger skjules (V110)
- [x] 3 «Berik kolonne» leser markeringen selv; katalog per nøkkeltype i minnet; knappen «Bruk markeringen» er fjernet (V109)
- [x] 4 Formålsfeltet vises i «Berik kolonne» så snart brukeren er innlogget (V111)
- [x] 5 Overskrift på nøkkelkolonnen (V112)
- [x] 6 «Datasheet-status» bare når en nøkkel har en status (V113)
- [x] 7 Grønne trekanter: **ikke mulig å slå av fra Office.js, så ingen omvei** (V114)
- [x] 8 «Oppdater»: linjen under boksen «Hentet med Datasheet» er fjernet (V115)
- [x] 9 Demoen kan prøves uten terminalen (V116)
- [x] 10 Vitest og Playwright for punkt 2–6 og 8
- [x] 11 Porten kjørt som CI (se testtall; røyktesten er ikke kjørt)
- [x] 12 Ny sjekkliste for Alex: «Sjekk i Excel, runde 2» under fase 2

Valg:

- V109 – «Berik kolonne» leser markeringen når fanen åpnes og når markeringen flytter seg mens fanen er åpen (samme 150 ms forsinkelse som for «Hentet med Datasheet»). Knappen «Bruk markeringen» er fjernet. Berikelsene per nøkkeltype hentes én gang i økten (klassen `Minne` i `src/markering.ts`) og tømmes ved innlogging og utlogging; et kall som feiler, huskes ikke. Den automatiske lesingen er «stille»: at det ikke er nøkler eller berikelser, står i teksten under overskriften og gir ingen melding (høyreklikk-veien viser fortsatt meldingen). Ny metode `markeringsadresse()` i `ExcelFlate` (Office.js: `getSelectedRange().address`) leser bare adressen, så sammenligningen av markeringer er billig. Alternativer: la knappen stå; hente katalogen hver gang. Hvorfor: brukeren visste ikke at hun måtte trykke på den, og katalogen endres ikke i løpet av en økt. Ulempe: får brukeren tilgang til en ny berikelse mens ruten er åpen, ser hun den først etter å ha logget ut og inn. Bør bli beslutning: nei
- V110 – En melding skjules når brukeren bytter fane og når markeringen har flyttet seg, men ikke mens en jobb pågår (et spørsmål som venter på svar, er alltid inne i en jobb). Tilleggets egne skrivinger (nytt ark, innsatt rad) flytter også markeringen i Excel; derfor settes utgangspunktet (`MarkeringsVakt.settBasis`) på nytt når hver jobb er ferdig, og endringer mens en jobb pågår, ignoreres. Konsekvens: markerer brukeren noe nytt akkurat mens en jobb pågår (typisk et API-kall), leses det ikke før hun markerer noe på nytt. Alternativer: tidsvindu etter hver skriving; skjule meldingen etter noen sekunder. Hvorfor: et tidsvindu er en gjetning, og utgangspunktet er enkelt å teste. Bør bli beslutning: nei
- V111 – Formålsfeltet står i «Berik kolonne» så snart brukeren er innlogget. Før markeringen er lest står det «Må fylles ut hvis berikelsen krever det»; etterpå «Må fylles ut for denne spørringen» eller «Valgfritt for denne spørringen». Erstatter detaljen i V95 om at feltet i «Berik kolonne» skjules til en berikelse er valgt. Bør bli beslutning: nei
- V112 – Overskrift på nøkkelkolonnen (B24). Spørsmålet «Sette inn en overskriftsrad?» har et tekstfelt «Overskrift på kolonnen med nøklene», fylt ut med «Fødselsnummer», «Organisasjonsnummer» eller «Kontonummer» etter typen (`NOKKELOVERSKRIFT` i `src/berik.ts`). Teksten skrives i nøkkelkolonnen i den nye raden. Brukes raden over markeringen i stedet (den er ledig i de nye kolonnene), skrives standardteksten i cellen over nøkkelkolonnen uten spørsmål, **bare hvis cellen er tom**. Står det noe i cellen, røres den ikke. En tom tekst i feltet skriver ingenting. Overskriften skrives som tekst og får ingen merknad (merknaden «Fra …» står på kolonnene tillegget lager). Svarer brukeren nei, er alt som før (avbrutt, ingenting skrevet). Alternativer: spørre også når raden over er ledig; la brukeren velge overskrift etter at kolonnene er skrevet. Hvorfor: spørsmål er bare nødvendig når en rad skal settes inn (B24); en ledig rad kan fylles uten å spørre, og å aldri overskrive er enkelt å forklare. Bør bli beslutning: nei (dekket av B24)
- V113 – Kolonnen «Datasheet-status» skrives bare når minst én nøkkel har en status (ingen treff, flere treff eller ugyldig). `koble` gir `harStatus`; uten status er kolonnen, typen og verdiene i raden fjernet, og merknadene settes på alle de nye kolonnene (ikke «alle unntatt den siste»). Bør bli beslutning: nei
- V114 – Grønne trekanter («Tall lagret som tekst»): jeg fant ingen måte å slå av feilvarselet for et område i Office.js. `@types/office-js` 1.0.618 (versjonen i `package.json`) har ingen treff på «ErrorChecking», «NumberAsText», «IgnoreError» eller «ErrorIndicator» (søkt med grep i `index.d.ts`). Forhåndsversjonen av typene og Microsofts dokumentasjon er ikke sjekket (nettsøk ble avvist i økten), så det kan finnes noe nyere. Ingen omvei er laget (på instruks). Konsekvens: nøkkelkolonner med tekstformat (fnr, orgnr, kontonr) kan vise grønn trekant i Excel. Det er en innstilling i Excel for hele programmet, ikke noe tillegget kan styre. Bør bli beslutning: nei
- V115 – I «Oppdater» er linjen under boksen «Hentet med Datasheet» (spørring, tid, formål) fjernet. Når tabellen er hentet med Datasheet, er linjen tom, og boksen vises (den lastes på nytt når fanen åpnes). Linjen står bare igjen for «Ingen tabell er markert» og «Tabellen er ikke hentet med Datasheet». Bør bli beslutning: nei
- V116 – Demoen: «Personer på et poststed» (parameterne `poststed`, påkrevd, og `fodt_etter`, valgfri dato; dataklasse personopplysninger; krever formål; 5000 rader) og «Virksomhet fra organisasjonsnummer» (berikelse for orgnr med navn, orgform, bransje og poststed, én rad per nøkkel fordi orgnr er unikt; dataklasse intern; krever ikke formål; 5000 rader). Katalogen for saksbehandler har nå 5 spørringer (var 3). Utkastet og versjonen til godkjenning har fått nye navn, så de ikke forveksles med de publiserte: «Stiftelse og nedleggelse for organisasjonsnummer» (utkast, `orgnr` → `stiftet`, `opphort`) og «Personer etter postnummer» (til godkjenning, parameteren `postnr`). Poststedet i sjekklisten er «Sørli» (64 personer, 36 født etter 01.01.1980), og 2020 gir 5 virksomheter. Demoskriptet legger bare til det som mangler: i et volum fra før blir de gamle navnene stående ved siden av de nye. Bruk tomme volumer. Bør bli beslutning: nei
- V117 – Vitest har ikke et DOM-miljø (ingen jsdom), og en ny avhengighet må godkjennes av kundens sikkerhetsfolk (V56). Logikken som trengs for punkt 2, 3 og 5 ligger derfor utenfor DOM-en (`MarkeringsVakt`, `Minne`, `skrivNokkelOverskrift` og `koble`) og er testet i Vitest; selve rute-oppførselen er testet i Playwright. I tillegg: hjelperen `fyll` i Playwright lukket «Skriv i arket»-feltet ved andre kall (attributtet `open` er en tom streng når det er satt); rettet.
- V118 – Oppgaveruten husker siste valgte berikelse per nøkkeltype i økten (klassen `SisteValg` i `src/markering.ts`, bare i minnet). Valget huskes når brukeren endrer listen og når en berikelse kjøres, og tømmes ved innlogging og utlogging, som berikelsesminnet. Når listen bygges på nytt (ny markering, fanebytte, høyreklikk), velges den huskede berikelsen hvis den fortsatt finnes i listen, ellers den første. Høyreklikk kjører den huskede berikelsen direkte når det finnes flere; uten husket valg står «Velg berikelse» som før. Meldingen etterpå har «Beriket med «navn».» (i linjen under teksten) når nøkkeltypen har flere berikelser; med bare én er meldingen som før, siden det ikke er noe å velge mellom. Alternativer: huske valget i `sessionStorage` (overlever å lukke ruten; avvist fordi minnet skal følge økten som berikelsesminnet); alltid vise navnet i meldingen. Bør bli beslutning: nei
- V119 – `leggMerknader` erstatter en merknad som ligger i cellen. Funn fra Alex' test i ekte Excel: etter at de nye kolonnene var tømt (Delete fjerner innholdet, ikke merknaden), feilet `add` for alle overskriftene, og arket viste kjørings-ID-en fra en eldre kjøring. Nå slettes den gamle først (`notes.getItemOrNullObject` for merknader, `comments.getItemByCell` for kommentarer), så legges den nye. Feiler det likevel for en celle, forsøkes den gamle slettet, og meldingen sier «Excel kunne ikke legge merknad på B1, C1 …; merknaden mangler der». Grensesnittet er endret: `leggMerknader` gir `{ lagt, mangler }` i stedet for et tall. Alternativer: la merknaden stå og bare melde feil (avvist: en gal kjørings-ID er verre enn ingen); fjerne merknader når kolonnene tømmes (kan ikke fanges opp i Office.js). Bør bli beslutning: nei

Testtall (2026-12-11, etter punkt 2–9; kjørt som CI: `uv sync --frozen --all-extras`, og bare `DATASHEET_TEST_*` i miljøfilene til pytest):

- ruff check og ruff format: grønt.
- pytest: 470 bestått og 3 hoppet over (Databricks), mot Postgres 17.7 og 16.11 (egne containere, fjernet etterpå). Før: 467. Nye: tre statiske tester av demoskriptet (`test_demo.py`).
- eslint, tsc og Vitest: tillegget 81 tester (var 68), admin-web 16.
- Playwright mot compose fra tomme volumer (`down -v`, så `up -d --build --wait`): tillegget 13 av 13 (fem nye i `brukeropplevelse.spec.ts`, én med demoflyten), admin-web 3 av 3.

Ikke kjørt eller verifisert:

- **`bash deploy/roykttest.sh`** er ikke kjørt (kan ikke kjøres i økten; Alex kjører den via CI når branchen er pushet). Røyktesten er endret: katalogen for saksbehandler skal ha 5 spørringer, og filteret `nokkeltype=orgnr` skal gi «Kontoer for organisasjonsnummer» og «Virksomhet fra organisasjonsnummer». Disse sjekkene er derfor heller ikke kjørt.
- **Ekte Excel:** ingenting av dette er prøvd i Excel. `markeringsadresse()` i `OfficeExcel` (`getSelectedRange().address`), `DocumentSelectionChanged` i oppgaveruten og at tilleggets egne skrivinger ikke teller som en ny markering (V110) er bare typesjekket, lintet og prøvd med den falske arbeidsboken. Se «Sjekk i Excel, runde 2».
- **Uten nett** (`uten-nett.yml`) er ikke kjørt på nytt etter denne runden. Ingen kode som åpner forbindelser er endret.
- **GitHub CI** er ikke kjørt (ikke pushet).

Husk berikelse (branch `husk-berikelse`, 2026-12-11, V118):

- [x] Husk siste valgte berikelse per nøkkeltype, velg den ved ny liste, høyreklikk kjører den direkte og sier hvilken
- [x] Vitest (`SisteValg`, 84 tester i tillegget, var 81) og Playwright (ny test i `rettelser.spec.ts`)
- [x] Sjekk i Excel, runde 3 (seks steg) under fase 2

Testtall: ruff grønn. eslint, tsc og Vitest grønne: tillegget 84 tester, admin-web 16. Playwright mot compose fra tomme volumer (`down -v`, `up -d --build --wait`): tillegget 14 av 14, admin-web 3 av 3. pytest er ikke kjørt (ingen Python-kode er endret, og Postgres-containerne til CI var ikke oppe i økten).

Rettelse: merknader som ligger i cellen fra før (V119):

- [x] `leggMerknader` sletter en eksisterende merknad (eller kommentar) før den nye legges (`src/excel/merknader.ts`, brukt av `OfficeExcel`)
- [x] Feiler det likevel, forsøkes den gamle slettet, og ruten nevner cellene som mangler merknad
- [x] Den falske arbeidsboken avviser `add` på en celle med merknad, og beholder merknaden når innholdet tømmes (som Delete i Excel)
- [x] Vitest (87 tester i tillegget, var 84) og Playwright (ny test i `rettelser.spec.ts`)
- [x] Nytt steg 7 i «Sjekk i Excel, runde 3»

Testtall: eslint og tsc grønne (tillegget og admin-web). Vitest: tillegget 87, admin-web 16. Playwright mot compose fra tomme volumer: tillegget 15 av 15, admin-web 3 av 3. pytest er ikke kjørt: ingen Python-kode er endret.

### Foreslåtte beslutninger

Godkjent av Alex 2026-12-11 og flyttet til `docs/beslutninger.md` som B21–B24 (med samme tekst).

- **B21 – Avvik beregnes ved hver kjøring (utkast).** Avviksreglene kjøres i API-et rett etter at en vanlig kjøring er logget, ikke som en planlagt jobb. Feil i reglene stopper aldri kjøringen. Konsekvens for fase 4: reglene må holdes raske (de bruker indeksen `kjoring_bruker_tid`), og en ny regel som ser bakover i tid, må tåle mange kjøringer.
- **B22 – Overvåkede nøkler som HMAC (utkast).** Lister med overvåkede nøkler lagres bare som HMAC med loggnøkkelen. Konsekvens for fase 4: bytte av loggnøkkel (B15) krever at listene leses inn på nytt, og rutinen for nøkkelbytte må si det.
- **B24 – Tillegget kan sette inn en overskriftsrad og nye kolonner (utkast).** Tillegget kan sette inn én overskriftsrad og nye kolonner i brukerens ark, bare etter spørsmål og uten å overskrive noe. Rader for treff settes aldri inn (B19). Se V96.
- **B23 – Styringsloggen er en egen hash-kjede (utkast).** Søk, eksport, verifisering, statistikk og behandling av avvik logges i `styringslogg` før svaret gis, med egen kjede og samme nøkkel. Konsekvens for fase 4: kontrollpunktene utenfor metadatabasen (B15) må dekke begge kjedene.

### Avvik

- **Fireøyneprinsippet vises ikke i nettleseren.** Ingen demobruker har både analytiker- og dataansvarligrollen, så porttesten viser at analytikeren nektes godkjenning (403, rollen mangler). At databasen avviser egen godkjenning også med begge roller, er dekket av pytest (`test_admin.py`, `test_katalog.py`).
- **Tabulator og vognretur foran formålet** fjernes allerede når formålet trimmes, så de når aldri CSV-en fra det feltet. Nøytraliseringen er likevel testet for alle seks tegnene.
- **Bygget av admin-web inneholder adresser til Microsoft** fra `@azure/msal-browser` (innloggingsadresser) og fra innloggingssiden i tillegget (`office.js`, bare i Office-modus). Admin-web laster dem ikke i Keycloak-oppsettet, og CSP-en stopper alt annet enn API-et og identitetsleverandøren.
- **Røyktesten krever tomme volumer.** Etter porttesten har katalogen en spørring til (trukket); kjøres røyktesten uten `down -v`, kan tellingen i katalogen bli feil. Røyktesten starter alltid med tomme volumer i CI.
- **Keycloak-realmen er endret** (ny klient `datasheet-admin`). Den importeres bare ved første oppstart: lag Keycloak på nytt (`up -d --force-recreate keycloak`) eller slett volumene.
- **Midlertidig fjernet:** styringsrutene i 403-testen i `test_roller.py` ble tatt ut mens rutene ble bygd, og lagt inn igjen sammen med dem.

### Ikke verifisert

- **Entra i admin-web:** `EntraPalogging` (MSAL) i en vanlig nettleser utenfor Office er ikke prøvd med en ekte appregistrering.
- **Admin-web bak kundens proxy med TLS:** adressen i `oppsett.json` kommer fra forespørselen. Proxyen må sende `X-Forwarded-Proto`, og uvicorn må stole på den (`--forwarded-allow-ips`). Ikke prøvd.
- **CI på GitHub:** ikke pushet. Jobben `admin` og porttesten i `roykttest` er ikke kjørt på GitHub. actionlint er grønn.
- **Ytelse:** avviksreglene og søk på nøkkel (JSONB) er ikke målt med store logger.
- **Nettlesere:** bare Chromium. Ingen sjekk med skjermleser.
- **Uten nett** er sjekket fra innsiden av API-containeren (sidene, oppsettet, admin- og styringsrutene, testkjøring, berikelse med avviksregler og verifisering). Nettleseren kan ikke nå portene uten nett, så admin-web er ikke klikket gjennom uten nett.

### Se på først

1. `api/app/avvik.py` og V81: reglene, terskelverdiene og at de kjøres ved hver kjøring (B21).
2. `api/app/styring.py`: søk, CSV-eksport og hva som skrives i styringsloggen (V83, V84). Et søk på fødselsnummer lagres med fødselsnummeret.
3. `db/migrations/versions/0005_admin_styring.py`: tabellene, triggerne og rettighetene til `datasheet_api`.
4. Godkjenningssiden i admin-web (`admin/src/sider/sporring.ts`) og V90: tilgang gis med egne kall etter godkjenningen.
5. `api/app/adminweb.py`: CSP og `oppsett.json`.
6. Utkastene B21–B23.

### Oppsummering

Fase 3 er ferdig på `fase-3-admin-styring` (ikke merget, ikke pushet). Branchen er laget fra `fase-2-excel-tillegg`, som heller ikke er merget, og må merges etter den.

Porten er oppfylt. Ruff er grønn. pytest gir 464 bestått og 3 hoppet over (Databricks), mot både Postgres 17 og 16. ESLint, `tsc` og Vitest er grønne for tillegget (46 tester) og admin-web (13 tester), og begge bygger. Playwright går gjennom mot compose: tillegget (5 tester) og porttesten for admin-web (2 tester). Porttesten går gjennom hele flyten: analytiker lager en berikelse, testkjører og sender; dataansvarlig godkjenner med SQL, testresultat og foreslåtte grupper side om side og gir saksbehandlere tilgang; saksbehandler kjører via API-et; dataansvarlig finner kjøringen i loggen, eksporterer CSV, verifiserer begge kjedene, behandler avviket og ser at søkene er logget. Testen viser også at analytikeren ikke kan godkjenne og at saksbehandleren verken når admin eller styring. Røyktesten går gjennom fra tomme volumer, nå med roller, demodata, styringslogg og admin-web med CSP. Uten nett virker admin- og styringsrutene, og et kall ut stoppes.

## Dokumentasjon

Branch `oppdater-prosjektbeskrivelse` (laget fra `main`, 2026-12-11; ikke merget, ikke pushet). `docs/prosjektbeskrivelse.md` var ikke oppdatert siden 10.12 og er nå ført fram til dagens status. Visjonen, problemet, målgruppen og de fem prinsippene er ikke rørt. Valgene under er tatt uten å spørre (på instruks) og kan endres. Ingen av dem rører de ufravikelige reglene.

- [x] 1 Seksjonen «Status» etter sammendraget (V120)
- [x] 2 Byggeplanen avhaket etter fase 0–3, og fase 4-punktene fra B13 og B17 lagt inn (V121)
- [x] 3 Datamodellen gjort lik migreringene `0001`–`0005` (V122)
- [x] 4 Endepunktene gjort lik rutene i `api/app/` (V123)
- [x] 5 Resten av dokumentet sjekket mot B1–B24 (V124)
- [x] 6 Risikoer og neste steg (V125)
- [x] 7 Henvisninger til filer, B-numre og V-numre sjekket med et skript: alle finnes

Valg:

- V120 – «Status» har dato 2026-12-11, sier at fase 0, 1 og 3 er ferdige og at fase 2 er bygget men ikke avsluttet, lister portene (1 oppfylt, 2 ikke oppfylt, 3 hører til fase 4) og nevner det som står i veien for Port 2: Entra-tenant med appregistreringer og en testbruker som ikke er Alex. Ingen testtall. Alternativer: ha fase 2 som «ferdig». Hvorfor: Port 2 er ikke oppfylt, og det skal ikke se ut som om den er det. Bør bli beslutning: nei
- V121 – Avhaking: fase 3 er helt avhaket. Fase 0 har ett punkt uavhaket (CI: skrevet og actionlint-grønn, men aldri kjørt på GitHub). Fase 1 har ett uavhaket (Databricks: bare enhetstester og token i adressen; B17). Fase 2 har to uavhaket: Entra (bare falske MSAL-svar, V68) og høyreklikk («Berik kolonne»; rettet i V94 og V118, men ikke bekreftet i Excel). Hver portlinje sier om porten er oppfylt. Fase 3 har ingen port i planen; det står nå. Nye punkter i fase 4: OAuth M2M for Databricks (B17), låsing av actions og basisbilder (B13), og utgivelse med signering, SBOM og oppgraderingstest (B6). B14- og B15-punktene fantes fra før; de er utvidet med B22 (rutine for nøkkelbytte), B23 (kontrollpunkter for begge kjeder) og V104 (verifiseringsteksten), og installasjonspunktet med B18 og B20. Punktet om hemmeligheter står uavhaket: miljøvariabler er gjort (V5, V32), hemmelighetslager ikke. Alternativer: avhake CI-punktet fordi workflowen finnes. Hvorfor: det er ikke prøvd der det skal kjøre. Bør bli beslutning: nei. *Endret samme dag: CI-punktet og høyreklikk-punktet er avhaket, fordi CI er grønn på GitHub og høyreklikk er bekreftet i Excel (se «Status 2026-12-11» under fase 2).*
- V122 – Datamodellen er lest fra migreringene, ikke fra koden. «Sju tabeller» er blitt «Ti tabeller»: `godkjenning`, `styringslogg` og `overvaket_nokkel` er nye (migrering `0005`). Nye felt som er tatt med: `tilgang.visningsnavn`, `kjoring.kjoring_id`, `bruker_id`, `sql_hash`, `grunn`, `test`, `hash_versjon`, og utvidelsene av `avvik` (`bruker_id`, `beskrivelse`, `behandlet_kommentar`). `pakrevd` skrives uten æ, som i migreringen. Databasebrukeren `datasheet_api` (migrering `0002`) har fått et eget avsnitt. Bør bli beslutning: nei
- V123 – Endepunktene står i tre tabeller (tillegg og drift, admin, styring), med rolle i de to siste. Nye i forhold til før: `helse`, `meg`, `openapi.json`, alle ruter under `admin/` og `styring/` utover de gamle, og `logg.csv`. Stien for tilganger er endret fra `/admin/tilganger/{id}` til `/admin/sporringer/{id}/tilganger`. `POST /admin/sporringer/{id}/test` er blitt `/admin/versjoner/{id}/test`, og `send`, `godkjenn` og `avvis` gjelder versjonen på samme måte. `PUT /admin/sporringer` er delt i `PATCH /sporringer/{id}` (beskrivelse og domene) og `PUT /versjoner/{id}` (utkastet). Admin-web under `/admin/` er nevnt i en setning, siden den ikke ligger under `/api/v1/`. Bør bli beslutning: nei
- V124 – Rettelser mot beslutningene (resten av dokumentet er lest mot B1–B24, og dette er alt som ble endret):
  - Tabellen `sporring_versjon`: «Låst når publisert» → låst fra `til_godkjenning`, ingen egen godkjenning (B9).
  - Revisjonslogg: «hash-kjede» → HMAC-SHA256 med nøkkel fra hemmelighetslageret, databasetriggere og egen databasebruker (B9, B15). Nøkler i loggen og perioder (B14). Styringsloggen (B23).
  - `kobling.hemmelighet_ref`: «Passord ligger i hemmelighetslager» → navnet på en miljøvariabel som starter med `DATASHEET_KOBLING_` (V32; B4).
  - Radnivå: `:bruker_enhet` er ikke laget (søkt i `api/app/`), og `:bruker` er `bruker_id` (B10). Teksten sier det.
  - Identitet og grupper fra tokenet, og at for mange grupper avvises (B10).
  - Databricks: «service principal» presisert til OAuth M2M (B17). Nøkkellisten: `IN (:nokler)` i Databricks, `= ANY` i Postgres (B4).
  - Flere treff per nøkkel (B19).
  - Dataklassen: godkjente klasser settes av kundens drift, ikke av dataansvarlig i admin-web (B12, B7).
  - Avviksregler: lagt til «mange avviste forsøk», overvåkede nøkler som HMAC (B22) og at reglene kjøres ved hver kjøring (B21).
  - Tillegget laster `office.js` fra Microsofts CDN (B18) og får oppsett fra miljøet (B20). Prinsipp 5 («kontakter aldri leverandøren», «kan installeres uten internett») er ikke endret, siden prinsippene ikke skulle skrives om; CLAUDE.md og B18 avgrenser regelen til API-et og sikker sone.
  - Admin-web: «enkelt komponentbibliotek» → CodeMirror 6, uten rammeverk (V56, V87). Testverktøy: Vitest lagt til.
  - Grenser: egen grense for avviste forsøk. SQL-kontroll ved lagring, publisering og hver kjøring (V38).
  - Repostrukturen har alle modulene i `api/app/`; `lisens.py` er merket «fase 4, ikke laget».

  Bør bli beslutning: nei (alt følger av eksisterende beslutninger)
- V125 – Risikoer og neste steg: ingenting er avhaket som ikke kan sjekkes i repoet. Arbeidsavtalen, navnet, OBI-kanalen og erstatningen etter Oracle, intern støttespiller og samtalene med saksbehandlere står åpne, og risikotabellen og «Åpne spørsmål» er uendret. «Opprett repoet og start fase 0» er avhaket. «Skriv de tre første demospørringene» står åpent, med en merknad om at demospørringer finnes (V40, V116) men ikke er laget ut fra samtalene. Alternativer: avhake demospørringene. Hvorfor: poenget var at de skulle komme fra svarene til saksbehandlerne. Bør bli beslutning: nei

Avvik og observasjoner:

- **Fase 2-statuslinjen i denne filen er utdatert.** Den sier at `fase-2-excel-tillegg` ikke er merget, men `git branch --merged main` viser at den er det (sammen med fase 3). Ikke rettet her; statuslinjene under fase 2 og 3 bør oppdateres av den som avslutter fasene. Prosjektbeskrivelsen følger git.
- **Ikke verifisert:** at hver rute i tabellene oppfører seg som beskrevet (rollene og stiene er lest fra koden, ikke kjørt), og at alt som er skrevet om Excel stemmer ut over det fremdrift.md selv sier. Ingen kode er endret, så ruff og pytest er ikke kjørt.
- Tre kommandoer i økten ble avvist (sammensatte skallkommandoer); jeg brukte Read og Edit i stedet. Ingen steg ble hoppet over.

## Testmiljø med Entra

Branch `entra-testmiljo` (laget fra `main`, 2026-12-11; ikke merget, ikke pushet). Mål: kjøre hele miljøet lokalt med innlogging fra en ekte Entra-tenant i stedet for Keycloak, og logge inn i Excel som en testbruker. Keycloak er fortsatt standard. Valgene er tatt uten å spørre (på instruks). Tenant-ID, klient-ID-er og gruppe-ID-er står bare i `deploy/.env` og `addin/oppsett.local.json`, begge utenfor git.

- [x] 1 `deploy/entra.yml`, variabler i `.env.example` og `.env` (V126, V127)
- [x] 2 Gruppen for demoens tilgang styres fra miljøet (V128)
- [x] 3 Lokalt oppsett for tillegget i Vite (V129)
- [x] 4 Admin-web med Entra: klient og redirect-adresse (V130)
- [x] 5 CORS og CSP sjekket (V132)
- [x] 6 Dokumentasjon i `deploy/README.md` og sjekklisten under
- [x] 7 Kontrollert som CI, så langt det lot seg gjøre (se «Ikke verifisert»)

Valg:

- V126 – Entra-miljøet er en compose-overstyringsfil, `deploy/entra.yml`, brukt med `-f docker-compose.yml -f entra.yml` og et eget prosjektnavn (`-p datasheet-entra`). Alternativer: bytte verdier i `docker-compose.yml`; én fil med profiler. Hvorfor: standardoppsettet er uberørt, så røyktesten og CI virker som før. Eget prosjekt gir egne volumer, og det trengs fordi demoskriptet ikke rører spørringer som finnes (V40), så tilgangen til Entra-gruppen ville aldri blitt lagt inn i volumer fra en Keycloak-kjøring. Keycloak starter fortsatt, men brukes ikke. Bør bli beslutning: nei
- V127 – Alle Entra-verdier leses fra `ENTRA_TENANT_ID`, `ENTRA_API_KLIENT_ID`, `ENTRA_TILLEGG_KLIENT_ID`, `ENTRA_GRUPPE_SAKSBEHANDLERE`, `ENTRA_GRUPPE_ANALYTIKERE` og `ENTRA_GRUPPE_DATAANSVARLIGE` i `deploy/.env`, med `${VAR:?melding}` så compose sier hvilken som mangler. Utsteder, autoritet, JWKS-adresse og scope (`api://<api-klient-id>/Datasheet.Kjor`) settes sammen av dem. `.env.example` har dem som kommentarer uten verdier. Rollene: analytikere → analytiker, dataansvarlige → dataansvarlig og styring. Hvorfor: verdiene er Alex' tenant og skal ikke i git, og færre variabler gir færre feil. Bør bli beslutning: nei
- V128 – Demospørringene får gruppen fra `DATASHEET_DEMO_SAKSBEHANDLER_GRUPPE` (standard `saksbehandlere`) og visningsnavnet fra `DATASHEET_DEMO_SAKSBEHANDLER_GRUPPE_NAVN`. Det gjelder tilgangene, den foreslåtte gruppen på versjonen til godkjenning og gruppen til demobrukeren i avviksdemoen. Uten oppsett er resultatet identisk med før (visningsnavnet på tilgangen er tomt, forslaget heter «Saksbehandlere»). `entra.yml` setter objekt-ID-en og «Saksbehandlere (Entra)». Tre tester i `api/tests/test_demo.py`. Bør bli beslutning: nei
- V129 – Vite serverer `addin/oppsett.local.json` som `/oppsett.json` når filen finnes, via en liten plugin i `vite.config.ts` (bare i `serve`, filen leses ved hvert kall, én loggmelding ved oppstart). Filen står i `.gitignore` og `addin/.dockerignore`, så den verken havner i git eller i bildet. `DATASHEET_LOKALT_OPPSETT=0` slår den av; Playwright setter det, så testene alltid går mot Keycloak. Playwright gjenbruker likevel en Vite-server som allerede går på 3000 (som før); den må stoppes først hvis den bruker den lokale filen. Bør bli beslutning: nei
- V130 – Admin-web bruker appregistreringen «Datasheet tillegg» (samme klient-ID), satt av `entra.yml` som `DATASHEET_ADMIN_ENTRA_*`. Innloggingen er MSAL med sprettoppvindu (`EntraPalogging`), og MSAL bruker som standard adressen til siden uten søk og hash som redirect-adresse (lest i `msal-browser` 5.31.1, `Configuration.mjs`). Admin-web på `http://localhost:8000/admin/` gir dermed redirect-adressen `http://localhost:8000/admin/`. Alex må legge den til i Azure (se «Det Alex må legge til i Azure»). Alternativer: egen appregistrering for admin. Hvorfor: én registrering mindre å sette opp, og samtykket til `Datasheet.Kjor` er allerede gitt. Bør bli beslutning: nei
- V131 – Gratisnivået (Entra ID Free) kan ikke tildele grupper til en app, så `ApplicationGroup` virker ikke. Tokenet har alle sikkerhetsgruppene brukeren er med i. Ingen kodeendring: API-et leser `groups` uansett, og de tre rollegruppene finnes i tokenet. Forskjellen fra en kunde: der kommer bare tildelte grupper med (B10), her også ikke-relaterte, og en bruker i svært mange grupper får `hasgroups` i stedet for listen og avvises med 403 (som skal skje). Står i `deploy/README.md`. Bør bli beslutning: nei
- V132 – CORS og CSP: ingen kodeendring trengtes. API-et godtar `https://localhost:3000` (står i `DATASHEET_CORS_OPPHAV` i compose; metodene GET og POST og headerne Authorization og Content-Type, som er det tillegget bruker). addin-web åpner `connect-src`, `frame-src` og `form-action` for `https://login.microsoftonline.com` når `DATASHEET_PALOGGING=entra` (lest i `addin/docker/15-datasheet-oppsett.envsh`; mønstrene godtar GUID-en i autoriteten og `api://…`-scopet). Admin-web gjør det samme i `csp()` i `api/app/adminweb.py`, og `test_csp_for_entra` dekker det. Vite i utvikling har ingen CSP. Ikke kjørt mot Entra. Bør bli beslutning: nei
- V133 – Excel er logget inn med en privat Microsoft-konto, ikke en konto fra tenanten. Da får tillegget ikke token fra Office (Nested App Authentication gir ingenting for en annen konto), og `EntraPalogging` faller tilbake til MSAL-vinduet. Det er ikke ekte single sign-on (B3); det vises først hos en kunde der Excel er logget inn med Entra-kontoen. Redirect-adressen for vinduet er `https://localhost:3000/taskpane.html`, som allerede er registrert. Bør bli beslutning: nei
- V134 – Innlogging med Entra hang fordi MSAL v5 krever at siden vinduet returnerer til, selv sender svaret videre (`broadcastResponseToMainFrame` fra `@azure/msal-browser/redirect-bridge`). Admin-web og `taskpane.html` startet i stedet hele appen i vinduet (`block_nested_popups`, funnet av Alex 2026-12-26). Begge sidene kjenner nå igjen svaret (`addin/src/palogging/retur.ts`) og sender det videre før noe annet starter. Alternativer: en egen retur-side. Hvorfor ikke: den krever en ny redirect-adresse i Azure hos hver kunde. Bør bli beslutning: nei
- V135 – Retter V133: MSAL faller ikke selv tilbake til et vindu når Office støtter NAA, men ikke kan gi token. Også `acquireTokenPopup` går da gjennom Office. `EntraPalogging` bytter derfor én gang til en vanlig MSAL-klient, og byttet varer til ruten lastes på nytt. Avbrudd og nettverksfeil gir ikke bytte. Byttet og uventede feil logges i konsollen med feilkode og eventuelt AADSTS-nummer, aldri med melding, brukernavn eller token. Vinduet kan stå åpent i ti minutter (MSAL har ett minutt som standard, for kort for første MFA-oppsett). Bør bli beslutning: nei

### Det Alex må legge til i Azure

Én ting, i appregistreringen **Datasheet tillegg** under *Authentication*, plattformen **Single-page application** (ikke Web):

- `http://localhost:8000/admin/` (admin-web i compose; med skråstrek til slutt, nøyaktig slik)

Valgfritt, bare hvis admin-web kjøres fra Vite (`npm run dev` i `admin/`, port 3100): `http://localhost:3100/`. Ingenting annet endres. Uten den første gir innlogging i admin-web feilen `AADSTS50011` (redirect-adressen stemmer ikke). Excel-tillegget trenger ingenting nytt.

### Sjekkliste for Alex

Kjøres fra rotmappen i repoet. Gå videre først når forrige steg ga det som står.

1. Legg til redirect-adressen over i Azure. *Forventet:* Azure lagrer den uten feil.
2. `docker compose -f deploy/docker-compose.yml down` (Keycloak-miljøet bruker de samme portene). *Forventet:* containerne stoppes. Noe annet kan holde port 3000 (se steg 5).
3. `docker compose -p datasheet-entra -f deploy/docker-compose.yml -f deploy/entra.yml up -d --build --wait`. *Forventet:* alle tjenester er `Healthy` eller `Exited` (migrering, demosporringer). Mangler en `ENTRA_*`-variabel, stopper compose med navnet på den.
4. Åpne `http://localhost:8000/api/v1/helse`. *Forventet:* `ok`. Se `docker compose -p datasheet-entra logs demosporringer`: «Publisert: …» for de fem spørringene.
5. Start Vite med HTTPS fra `addin/` (`DATASHEET_TLS_SERTIFIKAT` og `DATASHEET_TLS_NOKKEL`, som i `addin/README.md`; stopp en Vite som allerede går på 3000 først): `npm run dev`. *Forventet:* linjen «Lokalt oppsett: addin/oppsett.local.json serveres som /oppsett.json», og `https://localhost:3000/oppsett.json` viser `"palogging": "entra"`.
6. Åpne Excel og tillegget (manifestet med `node scripts/lag-manifest.mjs https://localhost:3000`, som før). *Forventet:* oppgaveruten viser «Logg inn».
7. Trykk «Logg inn» og logg inn som **sara** (saksbehandlere). Excel er logget inn med en privat konto, så innloggingen kommer i et eget vindu, ikke automatisk. *Forventet:* første gang krever Entra nytt passord og oppsett av MFA; deretter lukkes vinduet og ruten viser Sara som innlogget.
8. Åpne «Hent data». *Forventet:* katalogen viser spørringene Saksbehandlere (Entra) har tilgang til, blant dem «Personer på et poststed» og «Virksomhet fra organisasjonsnummer».
9. Velg «Personer på et poststed», poststed `Sørli`, skriv et formål og trykk «Hent data». *Forventet:* en tabell med personer settes inn i arket.
10. Skriv noen organisasjonsnumre i en kolonne, merk den, velg «Berik kolonne» og «Virksomhet fra organisasjonsnummer». *Forventet:* navn, organisasjonsform, bransje og poststed fylles ut ved siden av, og ugyldige nøkler merkes (B19, B24).
11. Åpne `http://localhost:8000/admin/` i nettleseren og logg inn som **dina** (dataansvarlige). Nettleseren er sannsynligvis ikke logget inn med tenantkontoen, så innloggingen kommer i et vindu. *Forventet:* admin-web åpner. Under Logg står Saras kjøringer, med Saras `oid` som bruker-ID. **anders** (analytikere) skal se spørringene, men ikke logg og styring.
12. Stopp med `docker compose -p datasheet-entra -f deploy/docker-compose.yml -f deploy/entra.yml down` (`-v` sletter dataene).

Går noe galt: `docker compose -p datasheet-entra -f deploy/docker-compose.yml -f deploy/entra.yml logs api`. 401 betyr at tokenet ikke ble godtatt (utsteder, publikum eller signatur; loggen sier hvilket), 403 med «hasgroups» betyr at brukeren er med i for mange grupper, og 403 uten det betyr at brukeren ikke er med i en gruppe som har tilgang.

### Kontroll

- ruff (check og format): grønn.
- pytest: **ikke som CI**. `uv sync --frozen --all-extras` er kjørt, men kommandoer med `DATASHEET_TEST_*` foran (og skript som setter dem) ble avvist i økten, så 203 tester med database ble hoppet over: 273 bestått, 203 hoppet over. De tre nye demotestene og resten uten database består.
- eslint, `tsc` og Vitest: grønne for tillegget (87 tester) og admin-web (16 tester).
- `docker compose config`: grønn både med og uten `entra.yml`; uten Entra-variabler stopper den med «Sett ENTRA_API_KLIENT_ID i deploy/.env». Den sammensatte konfigurasjonen er lest og stemmer med forventet utsteder, publikum, JWKS, `oid`, roller og admin-oppsett.
- Playwright mot compose fra tomme volumer (`down -v`, så `up -d --build --wait`, Keycloak): admin-web 3 av 3. **Tillegget er ikke kjørt:** port 3000 var opptatt av en HTTPS-server som ikke er min, antakelig din Vite for Excel, og jeg stoppet den ikke.
- Vite med lokalt oppsett: `/oppsett.json` returnerer innholdet i `oppsett.local.json` (prøvd på port 3055).

### Ikke verifisert

- **Alt mot Entra.** Ingenting er kjørt mot den ekte tenanten: token, `oid`, gruppene i tokenet, CORS fra `https://localhost:3000`, innlogging i Excel og i admin-web. At MSAL-vinduet i admin-web virker med redirect-adressen over, er lest fra koden, ikke prøvd.
- pytest med database og røyktesten (`deploy/roykttest.sh`), Playwright for tillegget: se «Kontroll».
- Den kjørende Keycloak-miljøet ble tatt ned med `down -v` for å teste fra tomme volumer. Demodata ble laget på nytt av compose; det du hadde lagt inn selv i admin-web, er borte.

### Oppsettet i Azure (gjort av Alex 2026-12-11)

Tenanten er Alex' private Default Directory (Entra ID Free), knyttet til en privat Microsoft-konto, ikke arbeidsgiveren. Prøveperioden på Entra ID P1 kunne ikke aktiveres («Try / Buy» er grået ut), så miljøet bruker gratisnivået (V131).

- [x] Grupper: Datasheet saksbehandlere, Datasheet analytikere, Datasheet dataansvarlige (Security, Assigned)
- [x] Testbrukere: `sara`, `anders`, `dina`, hver i sin gruppe. Passordene er bare hos Alex. Første innlogging krever nytt passord og MFA
- [x] Appregistrering «Datasheet API»: single tenant, `api://<klient-id>`, scope `Datasheet.Kjor`, groups-krav (Security groups, Group ID), `requestedAccessTokenVersion: 2`
- [x] Appregistrering «Datasheet tillegg»: single tenant, SPA med `https://localhost:3000/taskpane.html` og `brk-multihub://localhost:3000`, delegert `Datasheet.Kjor` med admin-samtykke
- [x] SPA-adressen `http://localhost:8000/admin/` i «Datasheet tillegg» (for admin-web, V130; lagt inn 2026-12-26)

### Første prøve mot Entra (2026-12-26)

- CI er grønn på `6902af8` (pytest på Postgres 16 og 17, røyktest, Playwright), altså før rettelsen under.
- Alex' prøve: compose og de fem demospørringene kom opp. Innlogging feilet i admin-web (V134) og i Excel («Noe gikk galt»; feilkoden er ikke kjent).
- Rettet (V134, V135). Prøvd i Chromium med ekte MSAL og en etterlignet Entra-tjeneste: før rettelsen hang vinduet på begge sidene, etter den lukkes det og brukeren er innlogget. ruff, pytest, eslint, `tsc`, Vitest og bygg er grønne.
- **Ikke verifisert:** innlogging mot den ekte tenanten og i Excel etter rettelsen, og Playwright med Keycloak (kjøres i CI).

### Neste steg (stand ved slutten av 2026-12-11)

1. Push `entra-testmiljo` og la CI kjøre pytest med database, røyktesten og Playwright (ble ikke kjørt i økten). Merge når den er grønn.
2. Legg til `http://localhost:8000/admin/` i Azure, og gå gjennom sjekklisten over (steg 2–12) med Sara, Anders og Dina.
3. Vedtatt 2026-12-26 (se `docs/beslutninger.md`): **B25 – Port 2 deles i to.** *2a, teknisk:* innlogging med Entra virker ende til ende (token, `oid`, grupper, roller, logg), prøvd av Alex med testbrukere i en egen tenant. *2b, brukervennlighet:* en person uten SQL-kunnskap, som ikke er Alex og ikke en kollega hos arbeidsgiveren (for eksempel familie eller venner), beriker en liste med fødselsnumre på under ett minutt uten hjelp; Keycloak holder. *Hvorfor:* Alex har ingen ekte saksbehandler å teste med før arbeidsavtalen er avklart, og de to delene tester ulike ting. Ekte single sign-on (Excel logget inn med tenantkontoen) prøves først hos piloten (V133).
4. Fase 4: start med loggperiodene (B14) og kontrollpunktene (B15, B23), som må være på plass før en pilot.
5. Utenfor koden: arbeidsavtalen (bierverv, rettigheter), navnet Datasheet, OBI-kanalen og samtaler med saksbehandlere (se `docs/prosjektbeskrivelse.md`).

## Fase 4 – Sikkerhet og leveranse

Status: ikke startet

Merk: Helm-chart, signerte bilder, SBOM, frakoblet installasjonspakke og oppgraderingstest (B5, B6).

Merk: revisjonsloggen i perioder med avsluttende kontrollpunkt, lagringstid satt av kunden og sletting av hele perioder (B14) **må være på plass før piloten**. Kontrollpunktene til kundens logginnsamling (B15) hører sammen med periodene, hvis de ikke kommer i fase 3. Bytte av HMAC-nøkkelen (B15) hører også sammen med periodene. Alle tre står i fase 4-sjekklisten i `docs/prosjektbeskrivelse.md`.

Merk (funn fra testen i Excel 2026-12-11, til DPIA-malen i godkjenningspakken): merknaden tillegget legger på overskriftene, viser brukerens navn i Office (Excel setter det inn selv), og har formål, parametere og kjørings-ID. Det samme gjelder metadataene ved en hentet tabell (V58). Alt følger filen når den deles. DPIA-malen må beskrive dette, og kunden må vurdere det sammen med reglene for deling av arbeidsbøker.
