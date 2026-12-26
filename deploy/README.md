# deploy

Drift av Datasheet. I fase 0–3 docker compose; Helm-chart kommer i fase 4 (se `helm.md`, B5).

## Start miljøet

```bash
cp deploy/.env.example deploy/.env          # bare falske testverdier
docker compose -f deploy/docker-compose.yml up -d --build
bash deploy/roykttest.sh                     # sjekker at alt virker
```

| Tjeneste | Adresse på verten | Hva |
| --- | --- | --- |
| `api` | http://localhost:8000/api/v1/helse | datasheet-api |
| `keycloak` | http://localhost:8080 | står i for Entra ID; realm `datasheet`, se `keycloak/README.md` |
| `addin-web` | http://localhost:8081 | tilleggets statiske filer (plassholder til fase 2) |
| `metadata` | localhost:5434 | Postgres for Datasheets metadata |
| `varehus` | localhost:5435 | demo-varehus med syntetiske data (`demo/varehus`) |
| `migrering` | – | kjører `alembic upgrade head` og avslutter før `api` starter |
| `demosporringer` | – | bare utvikling: publiserer tre demospørringer (`demo/sporringer`) og avslutter |

Alle porter er bare åpne på 127.0.0.1. Stopp med `docker compose -f deploy/docker-compose.yml down`
(legg til `-v` for å slette dataene).

## Nøkkelen til revisjonsloggen (B15)

Hash-kjeden i revisjonsloggen er HMAC-SHA256 med nøkkelen i `DATASHEET_LOGG_HMAC_NOKKEL`. Uten den
starter ikke API-et.

- Lag nøkkelen med `openssl rand -hex 32` og legg den i kundens hemmelighetslager (Key Vault,
  Kubernetes Secret eller lignende). **Aldri i metadatabasen**, og helst ikke tilgjengelig for den
  som administrerer metadatabasen. Da kan ikke en databaseadministrator skrive om loggen uten at
  verifiseringen oppdager det.
- Alle API-kopier må ha samme nøkkel, og verifiseringen trenger den samme nøkkelen.
- Ta vare på nøkkelen like lenge som loggen. Mistes den, kan loggen ikke verifiseres. Bytte av
  nøkkel er ikke støttet ennå (kommer med periodene i B14).
- I compose kommer nøkkelen fra `deploy/.env` (falsk verdi i `.env.example`).

## Uten internett

Når bildene er bygd, trenger miljøet ikke nett. `uten-nett.yml` kjører alt på et internt nett uten vei
ut, så det kan sjekkes (se kommentaren i filen).

## Entra ID i et ekte miljø (B3, B10)

Keycloak brukes bare lokalt. Hos kunden kontrollerer API-et tokens fra Entra ID. Appregistreringen
for API-et må settes opp slik:

- **v2-tokens:** sett `"accessTokenAcceptedVersion": 2` i manifestet til appregistreringen. Da er
  utstederen `https://login.microsoftonline.com/<tenant-id>/v2.0` og publikum klient-ID-en til API-et.
  Sett `DATASHEET_OIDC_ISSUER` og `DATASHEET_OIDC_AUDIENCE` til de verdiene.
- **Bare grupper som er tildelt appen:** sett `"groupMembershipClaims": "ApplicationGroup"` og tildel
  gruppene appen under *Enterprise applications → Users and groups*. Har en bruker for mange grupper
  i tokenet, sender Entra en henvisning (`_claim_names`/`hasgroups`) i stedet for listen. API-et
  avviser da kallet med 403 og en tydelig loggmelding, fordi tilgangen ikke kan avgjøres.
- **Stabil bruker-ID:** `oid` brukes som `bruker_id` (logg og godkjenninger). Den endres ikke ved
  navnebytte, slik `preferred_username` kan.
- **Gruppene er objekt-ID-er**, ikke navn. Tilganger lagres med objekt-ID-en.
- **Nøkkelsett:** `DATASHEET_OIDC_JWKS_URL=https://login.microsoftonline.com/<tenant-id>/discovery/v2.0/keys`.
  Kan ikke sikker sone nå Entra, legg nøkkelsettet i en fil og sett `DATASHEET_OIDC_JWKS_FIL`.
  Microsoft roterer nøklene jevnlig, så filen må oppdateres.

## Testmiljø med Entra

Hele miljøet på egen maskin, men med innlogging fra en ekte Entra-tenant (utviklertenant, Entra ID Free)
i stedet for Keycloak. Keycloak er fortsatt standard; dette er et tillegg som ikke rører røyktesten eller CI.

**Forutsetninger:** appregistreringene «Datasheet API» og «Datasheet tillegg», tre sikkerhetsgrupper
(saksbehandlere, analytikere, dataansvarlige) med testbrukere, som i `docs/fremdrift.md`, «Det Alex må
gjøre», punkt 3. Verdiene (tenant-ID, klient-ID-er og gruppenes objekt-ID-er) står i `deploy/.env` under
`ENTRA_*`; `deploy/.env.example` viser navnene. Mangler en, stopper compose og sier hvilken.

```bash
# Keycloak-miljøet bruker de samme portene; stopp det først:
docker compose -f deploy/docker-compose.yml down
# Entra-miljøet har eget compose-prosjekt, og dermed egne volumer:
docker compose -p datasheet-entra -f deploy/docker-compose.yml -f deploy/entra.yml up -d --build --wait
```

`deploy/entra.yml` overstyrer bare innloggingen: utsteder (`…/<tenant>/v2.0`), publikum (klient-ID til
API-et), nøkkelsett fra Entra, `oid` som bruker-ID, rollene som objekt-ID-er, og påloggingen i admin-web og
addin-web. Demospørringene gir gruppen «Saksbehandlere (Entra)» (objekt-ID-en) tilgang. Fordi demoskriptet
ikke rører spørringer som finnes fra før, må Entra-miljøet ha egne volumer; ikke bytt mellom Keycloak og
Entra i samme prosjekt uten `down -v`.

Tillegget i Excel kjøres fra Vite på `https://localhost:3000` (HTTPS, se `addin/README.md`) med
`addin/oppsett.local.json` (ikke i git) som peker på Entra og `http://localhost:8000`. Admin-web ligger på
`http://localhost:8000/admin/`. addin-web (port 8081) får også Entra-oppsettet, men kan ikke brukes til
innlogging, siden `http://localhost:8081` ikke er en registrert redirect-adresse.

Stopp med `docker compose -p datasheet-entra -f deploy/docker-compose.yml -f deploy/entra.yml down`
(`-v` sletter dataene).

**Hva som skiller testmiljøet fra en kunde:**

- **Grupper:** Entra ID Free kan ikke tildele grupper til en app (`ApplicationGroup`). Tokenet har derfor
  *alle* sikkerhetsgruppene brukeren er med i, ikke bare de som er tildelt Datasheet. Hos en kunde settes
  `groupMembershipClaims: ApplicationGroup` (se over), og bare tildelte grupper kommer med.
- **Én tenant for alt:** brukerne og appregistreringene ligger i samme tenant, og samtykket er gitt av
  administratoren. Hos en kunde styrer kundens IT appregistreringene og samtykket.
- **Innlogging i Excel:** Excel er logget inn med en privat Microsoft-konto, ikke med en konto fra
  tenanten, så Excel kan ikke gi tillegget et token (ingen ekte single sign-on, B3). Innloggingen kommer i et
  eget vindu. Hos en kunde med Microsoft 365 og kontoen fra Entra i Excel, skal det gå uten vindu (ikke prøvd).
- **Første innlogging** for en testbruker krever nytt passord og oppsett av MFA (Security defaults).
- **Nett:** miljøet henter nøkkelsett fra `login.microsoftonline.com` og tillegget laster `office.js`. Det er
  testmiljøet, ikke «uten internett». Hos en kunde uten vei ut brukes `DATASHEET_OIDC_JWKS_FIL`.
- **Adresser:** `http://localhost`, ikke kundens `https`-adresser. Compose kjører ikke bak kundens inngang (B2).

## Databricks i et ekte miljø (B1, B4)

Tjenestekontoen (service principal) Datasheet kobler til med, skal bare kunne lese views i
skjemaet `datasheet`:

- `USE CATALOG` på katalogen, `USE SCHEMA` og `SELECT` på skjemaet `datasheet`. Ingenting annet.
- **Ikke `USE CONNECTION`** på noen Unity Catalog-tilkobling. Da kan verken `http_request` eller
  `remote_query` nå ut av plattformen, selv om SQL-kontrollen skulle slippe en slik funksjon gjennom.
- **Ingen tilgang til secret scopes** (ingen `READ` på noe scope), så `secret()` og `try_secret()`
  ikke kan lese hemmeligheter.
- Ingen tilgang til volumer, eksterne lokasjoner eller lagringskontoer (`READ FILES`), og ingen
  `EXECUTE` på modell- eller søkeendepunkter (`ai_query`, `vector_search`).

SQL-kontrollen sperrer de samme funksjonene (`api/app/sqlkontroll.py`), men den er bare en ekstra
sikring. Rettighetene til tjenestekontoen er sperren.

## Loggperioder, nøkkelbytte og sletting (B14, B15, B22, B26, B27)

Revisjonsloggen (`kjoring`) og styringsloggen (`styringslogg`) deles i kalendermåneder i tabellen
`logg_periode`. Kontrollpunkter (`type: "kontrollpunkt"`) skrives som enkeltlinjes JSON uten
personopplysninger til standardutgang (stdout) for kundens logginnsamling i sikker sone.

### Vedlikeholdsjobber

```bash
python -m app.loggvedlikehold avslutt             # Avslutt åpne perioder fra tidligere måneder
python -m app.loggvedlikehold avslutt --tidlig    # Avslutt inneværende periode tidlig (nødrotasjon)
python -m app.loggvedlikehold kontrollpunkt       # Skriv kontrollpunkter for begge kjeder til stdout
python -m app.loggvedlikehold slett               # Slett avsluttede perioder eldre enn lagringstiden
```

`slett` krever `DATASHEET_VEDLIKEHOLD_METADATA_URL` (koblet med rollen `datasheet_vedlikehold`) og
`DATASHEET_LOGG_LAGRINGSTID_MANEDER`. Uten lagringstid slettes ingenting. Perioder med ubehandlede
avvik stoppes med en tydelig melding til avvikene er behandlet.

### Rutine for nøkkelbytte (B22, B27)

1. Generer ny nøkkel (minst 32 tegn, f.eks. `openssl rand -hex 32`) og ny nøkkel-ID (f.eks. `k2027-01`).
2. Flytt forrige `DATASHEET_LOGG_HMAC_NOKKEL` med tilhørende ID inn i `DATASHEET_LOGG_GAMLE_NOKLER`
   (JSON-objekt eller `id=nokkel`-par), så eldre perioder fortsatt kan verifiseres.
3. Oppdater `DATASHEET_LOGG_NOKKEL_ID` og `DATASHEET_LOGG_HMAC_NOKKEL`, og start API-et på nytt.
   Ved nødrotasjon midt i en måned kan `avslutt --tidlig` kjøres først (API-et avslutter også
   automatisk åpen periode når `nokkel_id` endres).
4. **Overvåkede nøkler (B22):** fordi overvåkede nøkler lagres som HMAC med den aktive nøkkelen, må
   listene i admin-web under **Overvåkede nøkler** slettes og leses inn på nytt etter nøkkelbytte.
5. Verifiser kjedene i admin-web under **Verifisering** og bekreft at begge kjedene er hele.

