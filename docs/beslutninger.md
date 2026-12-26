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

## B9 – Reglene håndheves også i databasen (2026-12-10)

Revisjonsloggen og spørringsversjonene er beskyttet med triggere i metadatabasen, ikke bare i API-et:

- `kjoring` avviser UPDATE, DELETE og TRUNCATE.
- En versjon er låst så snart den sendes til godkjenning. Bare overgangene `utkast → til_godkjenning`, `til_godkjenning → utkast` (avvist), `til_godkjenning → publisert` og `publisert → trukket` er lov, og en overgang kan bare endre status og godkjenningsfeltene. SQL, kobling, nøkkeltype, dataklasse og parametere kan bare endres i et utkast.
- Ingen kan godkjenne sin egen versjon (`godkjent_av <> opprettet_av`).

I produksjon kjører API-et med en egen databasebruker som ikke eier tabellene og bare har `SELECT`/`INSERT` på `kjoring`. Migreringene kjører med en annen bruker som eier skjemaet.

*Hvorfor:* den som eier en tabell, kan slå av triggere. Skiller vi eier og API-bruker, kan verken en feil i API-et eller et innbrudd i API-et endre loggen eller en godkjent spørring. Låsen fra `til_godkjenning` hindrer at SQL-en endres mellom godkjenning og publisering. Dette er et sterkt salgsargument overfor dataansvarlig.

## B10 – Identitet og grupper fra tokenet (2026-12-10)

API-et godtar bare RS256-tokens med riktig utsteder og publikum. Fra Entra brukes v2-tokens (`accessTokenAcceptedVersion: 2`).

- **Stabil ID:** `bruker_id` er `oid` i Entra og `sub` i Keycloak (kan overstyres med `DATASHEET_OIDC_BRUKER_ID_CLAIM`). Den brukes i loggen, i godkjenninger og i radnivåparameteren `:bruker`.
- **Visningsnavn:** `bruker` er `preferred_username`. Det kan endres og brukes bare til visning.
- **Grupper:** fra `groups`. I Entra er det objekt-ID-er, ikke navn, så `tilgang.ad_gruppe` lagrer objekt-ID-en, og admin-web viser navnet. Appregistreringen sender bare grupper som er tildelt appen.
- **For mange grupper:** sender Entra `_claim_names`/`hasgroups` i stedet for listen, avvises kallet med en tydelig loggmelding. Det behandles aldri som en tom gruppeliste.

*Hvorfor:* tilgangsstyringen bygger på dette, og det er vanskelig å endre når kunder har lagt inn tilganger. Brukernavn endres ved navnebytte; `oid` gjør det ikke.

## B11 – Postgres 16 som minste versjon for metadatabasen (2026-12-10)

Metadatabasen krever PostgreSQL 16 eller nyere. CI tester mot 16 og 17; compose bruker 17.

*Hvorfor:* kundens administrerte Postgres (B5) må være en versjon vi tester mot. 16 finnes hos alle store leverandører og er fortsatt mye brukt.

## B12 – Godkjente dataklasser er driftsoppsett (2026-12-10)

Hvilke dataklasser kanalen er godkjent for, settes av kundens drift i oppsettet (for eksempel `DATASHEET_TILLATTE_DATAKLASSER`), ikke i admin-web. API-et avviser kjøring av en versjon med en dataklasse som ikke står på listen, og en versjon kan ikke publiseres med en slik dataklasse. `sporring_versjon.dataklasse` er fri tekst og må stemme med listen.

*Hvorfor:* godkjenningen av kanalen er en beslutning kunden tar utenfor Datasheet (B2, B7). Analytiker og dataansvarlig skal ikke kunne utvide den selv.

## B13 – Forsyningskjede i CI (2026-12-10)

Fra fase 4 er alle GitHub Actions låst til commit-SHA og alle basisbilder til digest, i tillegg til versjonsnummer. Dependabot eller Renovate foreslår oppdateringer.

*Hvorfor:* kunden kjører bildene i sikker sone og vil spørre hvordan de er bygd. Signering og SBOM (B6) henger bare på greip hvis byggesteget også er låst.

## B14 – Nøkler i revisjonsloggen (2026-12-10)

De normaliserte, gyldige nøklene i en berikelse lagres i `kjoring.parametre` og dekkes av hashen. Ugyldige nøkler lagres ikke, bortsett fra i avviste forsøk (avkortet).

- **Lagringstiden** for loggen settes av kunden.
- **Perioder:** kjeden deles i perioder som hver avsluttes med et kontrollpunkt (antall rader og siste hash). En hel periode kan slettes når lagringstiden er ute, mens kontrollpunktet beholdes, så kjeden kan verifiseres videre uten de slettede radene.
- **Tilgang:** lesetilgang til loggen er like følsom som tilgang til dataene og styres for seg.
- Periodene og slettingen må være på plass **før piloten** (fase 4).

*Hvorfor:* revisjonen må kunne svare på «hvem slo opp denne personen, når og med hvilket formål». Det er hele poenget med loggen i bank, forsikring og etat. Da blir loggen et register med personopplysninger (fnr), og DPIA-en krever lagringstid og sletting som ikke bryter kjeden.

*Alternativer som ble vurdert:* HMAC av hver nøkkel (søkbart bare for den som har nøkkelen); bare antall nøkler (kan ikke svare på spørsmålet over).

## B15 – Forankring av revisjonsloggen (2026-12-10)

- **HMAC:** hash-kjeden er HMAC-SHA256 med en nøkkel fra kundens hemmelighetslager (`DATASHEET_LOGG_HMAC_NOKKEL`), aldri fra metadatabasen. API-et starter ikke uten nøkkelen, og verifiseringen avviser rader med en hash-versjon den ikke kjenner.
- **Kontrollpunkter:** antall rader og siste hash sendes jevnlig til kundens egen logginnsamling i sikker sone, så det finnes en kopi utenfor metadatabasen. Kommer i fase 3 eller 4, sammen med periodene i B14. Retningsregelen gjelder: kontrollpunktene skrives til API-ets egen logg (stdout) eller hentes av kunden; API-et åpner ingen forbindelser ut av sikker sone.

*Hvorfor:* med ren SHA-256 kan den som eier metadatabasen, skrive om kjeden fra et punkt og beregne nye hasher. Med HMAC trenger hun også nøkkelen. Kontrollpunktene utenfor databasen oppdager det kjeden alene ikke kan: at de siste radene er slettet, eller at noen med både database og nøkkel har skrevet om kjeden.

## B16 – Tilgang med flere grupper (2026-12-10)

Er brukeren med i flere grupper som har tilgang til samme spørring, gjelder den høyeste radgrensen. Formål kreves hvis minst én av gruppene krever det.

*Hvorfor:* tilgang gis til grupper (B1), så en bruker i to grupper skal få minst radgrensen hver gruppe gir. Et formålskrav er derimot en kontroll dataansvarlig har satt; det skal ikke kunne gås forbi ved at brukeren også er med i en gruppe uten krav.

## B17 – Pålogging mot Databricks (2026-12-10)

Koblingen til Databricks bruker OAuth M2M med en service principal før noen kobler til et ekte arbeidsområde. Et personlig token (PAT) i adressen i `DATASHEET_KOBLING_<NAVN>` er bare for utvikling mot test-arbeidsområdet.

*Hvorfor:* et PAT er knyttet til en person, varer lenge og roteres manuelt. En service principal med OAuth M2M gir kortlevde tokens, kan styres av kundens IT og er det prosjektbeskrivelsen forutsetter.

## B18 – office.js fra Microsofts CDN (2026-12-10)

Tillegget laster `office.js` fra `https://appsforoffice.microsoft.com/lib/1/hosted/office.js`. Alt annet pakkes med og serveres av addin-web. Lastingen skjer i Excel på saksbehandlerens laptop, ikke i sikker sone; API-et åpner fortsatt ingen forbindelser ut. CSP-en til addin-web åpner bare for den adressen, API-et og identitetsleverandøren.

Retningsregelen i CLAUDE.md gjelder API-et og alt i sikker sone. Tillegget på laptopen kan laste `office.js` fra Microsoft og logge inn mot identitetsleverandøren, ikke noe annet.

*Hvorfor:* Microsoft krever at tillegg i AppSource og sentralisert utrulling bruker CDN-versjonen, og Excel har den uansett. Kunder som stenger laptopen for Microsofts CDN, kan ikke bruke tillegget; det må stå i installasjonsveiledningen (fase 4).

## B19 – Flere treff per nøkkel ved berikelse (2026-12-10)

- Gir en nøkkel flere rader, fylles ingen verdier for den nøkkelen, og statuskolonnen sier «N treff – bruk Hent data». Ingen treff gir «Ingen treff».
- Rader settes aldri inn i brukerens ark.
- Admin-web advarer ved testkjøring når en berikelse gir flere rader per nøkkel.

*Hvorfor:* uten `ORDER BY` er «første rad» tilfeldig og kan endre seg mellom kjøringer. I en sak er en verdi som ser riktig ut, men er feil, verre enn en tom celle.

## B20 – Oppsett for tillegget ved kjøring (2026-12-10)

addin-web lager `oppsett.json`, manifestet og CSP-en fra miljøvariabler ved oppstart. Samme bilde brukes hos alle kunder; verdiene sjekkes mot strenge mønstre, og feil oppsett stopper containeren.

*Hvorfor:* kunden kan bytte adresse eller identitetsleverandør uten nytt bygg, og bildet som kjører, er det samme som er signert. Påvirker Helm-chartet og installasjonsveiledningen i fase 4.

## B21 – Avvik beregnes ved hver kjøring (2026-12-11)

Avviksreglene kjøres i API-et rett etter at en vanlig kjøring er logget, ikke som en planlagt jobb. Feil i reglene stopper aldri kjøringen.

- Reglene må holdes raske (de bruker indeksen `kjoring_bruker_tid`), og en ny regel som ser bakover i tid, må tåle mange kjøringer.

*Hvorfor:* avviket finnes med en gang, det trengs ingen planlegger i sikker sone, og reglene ser nøyaktig raden som ble skrevet.

## B22 – Overvåkede nøkler som HMAC (2026-12-11)

Lister med overvåkede nøkler lagres bare som HMAC av den normaliserte nøkkelen med loggnøkkelen, aldri i klartekst.

- Bytte av loggnøkkel (B15) krever at listene leses inn på nytt, og rutinen for nøkkelbytte må si det.

*Hvorfor:* den som leser metadatabasen, skal ikke se hvem som står på listen.

## B23 – Styringsloggen er en egen hash-kjede (2026-12-11)

Søk, eksport, verifisering, statistikk og behandling av avvik logges i `styringslogg` før svaret gis, med egen kjede og samme nøkkel.

- Kontrollpunktene utenfor metadatabasen (B15) må dekke begge kjedene.

*Hvorfor:* styring er ikke kjøring av spørringer, og kjedene skal kunne verifiseres hver for seg.

## B24 – Tillegget kan sette inn en overskriftsrad og nye kolonner (2026-12-11)

Tillegget kan sette inn én overskriftsrad og nye kolonner i brukerens ark, bare etter spørsmål og uten å overskrive noe. Rader for treff settes aldri inn (B19).

*Hvorfor:* nye kolonner må ha overskrift for å kunne brukes, og brukeren har bygd arket sitt rundt radene; ingenting skal overskrives eller flyttes uten at hun har svart ja.

## B25 – Port 2 deles i to (2026-12-26)

- **2a, teknisk:** innlogging med Entra virker ende til ende (token, `oid`, grupper, roller og logg), prøvd av Alex med testbrukere i en egen tenant.
- **2b, brukervennlighet:** en person uten SQL-kunnskap, som ikke er Alex og ikke en kollega hos arbeidsgiveren, beriker en liste med fødselsnumre på under ett minutt uten hjelp. Keycloak holder.

2a må være oppfylt før fase 4 bygges videre på `main`. 2b kan gå parallelt med fase 4, men må være oppfylt før piloten. Ekte single sign-on (Excel logget inn med tenantkontoen) prøves først hos piloten (V133).

*Hvorfor:* de to delene tester ulike ting, og Alex har ingen ekte saksbehandler å teste med før arbeidsavtalen er avklart.

*Erstatter* Port 2 i prosjektbeskrivelsen.

## B26 – Perioder og sletting i loggene (2026-12-26)

- **Perioder:** både revisjonsloggen og styringsloggen deles i kalendermåneder. Hver periode avsluttes med et kontrollpunkt (B14), som beholdes når radene slettes.
- **Lagringstid:** settes av kunden. Uten lagringstid slettes ingenting.
- **Rettigheter:** en egen databaserolle for vedlikehold kan bare slette hele perioder som er avsluttet og eldre enn lagringstiden. API-ets bruker, `datasheet_api`, kan fortsatt aldri slette eller endre (B9).
- **Avvik:** avvikene som peker på kjøringer i perioden, slettes sammen med den. Har perioden ubehandlede avvik, stoppes slettingen med en tydelig melding til de er behandlet.

*Hvorfor:* loggen og avvikene er personopplysninger, og DPIA-en krever at de kan slettes (B14). Et ubehandlet avvik skal ikke forsvinne uten at noen har sett på det.

*Endrer* regelen «bare tillegg» i CLAUDE.md og B9 på ett punkt: hele, avsluttede og utløpte perioder kan slettes av vedlikeholdsrollen. Enkeltrader kan fortsatt aldri endres eller slettes.

## B27 – Bytte av nøkkelen til loggene (2026-12-26)

- Nøkkelen til hash-kjedene (B15) byttes bare når en ny periode starter. Hver periode har ID-en til nøkkelen den er skrevet med, aldri selve nøkkelen.
- Ved nødrotasjon kan en periode avsluttes tidlig, så en ny periode med ny nøkkel starter med en gang.
- Gamle nøkler beholdes i kundens hemmelighetslager så lenge radene i perioden finnes. Mangler nøkkelen, melder verifiseringen feil; perioden regnes aldri som hel.
- Listene med overvåkede nøkler må leses inn på nytt etter et bytte (B22).

*Hvorfor:* én nøkkel per periode gjør at eldre perioder kan verifiseres etter et bytte, uten å skrive om noen rader.

## B28 – Hemmeligheter fra monterte filer (2026-12-26)

API-et leser hemmeligheter fra miljøvariabler eller fra filer som kundens plattform monterer fra hemmelighetslageret. API-et har ingen klient for Key Vault eller andre hemmelighetslagre.

*Hvorfor:* API-et åpner ingen nye forbindelser, i tråd med retningsregelen (B2), og samme løsning virker med alle hemmelighetslagre plattformen støtter.
