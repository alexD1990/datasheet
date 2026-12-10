# Beslutninger

Hver beslutning har et nummer, en dato og en begrunnelse. Denne filen går foran prosjektbeskrivelsen der de er uenige. Nye beslutninger legges til nederst; gamle endres ikke, men kan erstattes av en ny («Erstatter B4»).

## B1 – Tilgang til spørring, ikke til tabell (2026-12-10)

Brukeren får lov til å kjøre en godkjent spørring. API-et kjører den med en tjenestekonto som bare kan lese, helst bare views. Brukeren trenger ingen tilgang til databasen.

*Hvorfor:* dataansvarlig vil ikke gi saksbehandlere lesetilgang til tabeller. Det er dette som skiller Datasheet fra Power Query og Databricks' eget Excel-tillegg, som begge krever at brukeren selv har lesetilgang.

## B2 – Sikker sone etter OBI-mønsteret (2026-12-10)

API-et, metadatabasen og admin-web står i kundens sikre sone ved siden av datavarehuset. Laptopen kaller inn gjennom kundens egen sikre inngang; API-et åpner aldri forbindelser ut. Kunden eier og godkjenner åpningen og hvilke dataklasser som får gå gjennom den. Målet er et nytt endepunkt bak en inngang kunden allerede har godkjent (som for OBI), ikke en ny tunnel.

*Hvorfor:* i etater forlater skarpe data bare sikker sone gjennom godkjente kanaler. OBI brukes i dag fra laptop utenfor VDI, så mønsteret er allerede godkjent.

## B3 – Pålogging med Entra ID (2026-12-10)

Entra ID (Microsoft 365) med kundens MFA. Excel-tillegget bruker single sign-on. Ingen egen brukerdatabase; tilgang gis til grupper fra tokenet. Keycloak brukes bare lokalt som stand-in. Kontroll av tokens må virke uten internett: nøklene for tokenkontroll hentes og mellomlagres, og kan lastes inn manuelt.

## B4 – Koblinger i første versjon: PostgreSQL og Databricks (2026-12-10)

- **PostgreSQL:** utvikling, test og demo (syntetiske data fra kontoscript). Kjører lokalt i docker compose.
- **Azure Databricks:** første ekte plattform. Utvikles mot et eget test-arbeidsområde (gratisutgaven), aldri mot arbeidsgiverens miljø.
- **Kobling nummer tre** velges av første pilotkunde (sannsynligvis Oracle, SQL Server eller Snowflake).

Alle koblinger implementerer samme grensesnitt (se `docs/arkitektur.md`): pålogging, SQL-dialekt, binding av parametere og lister, grenser og merking av spørringen med kjørings-ID.

*Erstatter* «Azure Databricks først, deretter Oracle» i prosjektbeskrivelsen.

## B5 – Driftsform: containere (2026-12-10)

Datasheet leveres som containerbilder: `datasheet-api` (som også serverer admin-web og styringsflate), `addin-web` (bare tilleggets statiske filer) og en Postgres for metadata (i produksjon helst kundens administrerte Postgres).

- Fase 0–3: docker compose.
- Fase 4: Helm-chart for Kubernetes (AKS, OpenShift e.l.), fordi pilotkunden nesten sikkert kjører Kubernetes. Azure Container Apps som alternativ.
- Databricks App er ikke prioritert: den virker neppe der Databricks er låst til sikker sone.

API-et er tilstandsløst; all tilstand ligger i Postgres, så det kan kjøres i flere kopier.

*Endrer* prosjektbeskrivelsen: Helm-chart flyttes fra «Utenfor MVP» til fase 4. Høy tilgjengelighet og klynging er fortsatt utenfor MVP.

## B6 – Versjoner og oppdatering (2026-12-10)

- Kundene får aldri kildekoden, bare ferdige versjoner.
- En versjon lages med `git tag vX.Y.Z`. GitHub Actions kjører tester (også oppgradering fra forrige versjon), bygger bildene, signerer dem, lager SBOM og publiserer en GitHub Release med endringslogg og frakoblet pakke.
- Bildene ligger i et privat register med egen lesenøkkel per kunde.
- Kunden henter versjonen inn i sitt interne register og installerer selv, først i test. I praksis endrer de bare versjonsnummeret.
- Metadatabasen oppdateres automatisk med Alembic før nye containere starter. Migreringene virker med både forrige og ny versjon, så oppdatering skjer uten nedetid og kan rulles tilbake.
- API-et er versjonert (`/api/v1/`) og støtter forrige versjon av tillegget i en periode.
- Vi støtter de siste to–tre versjonene. Sikkerhetsrettelser varsles i egen kanal.

## B7 – Revisjonslogg og dataklasser (2026-12-10)

- Loggen er bare tillegg, med hash-kjede og et endepunkt som verifiserer kjeden. Resultatdata lagres aldri.
- Kjørings-ID sendes med til plattformen som merkelapp der den støtter det, så plattformens egen logg kan kobles til Datasheets logg.
- Hver spørringsversjon har en `dataklasse`. Kunden godkjenner kanalen for bestemte dataklasser, og API-et avviser kjøringer utenfor.

## B8 – Forretningsmodell og målgruppe (2026-12-10)

Kommersiell lisens, ikke open core. Signert lisensfil som sjekkes lokalt, med myk håndheving (varsler, ikke stopp). Første målgruppe er bank og forsikring (gjerne via alliansene), deretter etater.
