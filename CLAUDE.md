# Datasheet – arbeidsinstruks

Les denne filen før du gjør noe i repoet. Den gjelder for alle økter, både i Claude Code og i chat.

## Hva vi bygger

Datasheet gir saksbehandlere i banker, forsikring og etater svar fra datavarehuset rett i Excel, uten SQL og uten egen databasetilgang. Analytikere skriver godkjente spørringer, dataansvarlige styrer hvem som får kjøre dem, og hver kjøring logges med formål.

Løsningen er selvhostet. API-et står i kundens sikre sone ved siden av datavarehuset. Saksbehandlerens laptop når API-et bare gjennom kundens godkjente inngang og får bare svar på godkjente spørringer, aldri databasekoblingen.

## Les dette før du starter

1. `docs/beslutninger.md` – alle beslutninger. **Går foran prosjektbeskrivelsen der de er uenige.**
2. `docs/arkitektur.md` – hvordan delene henger sammen, flyten for en kjøring, koblinger, drift og oppdatering.
3. `docs/prosjektbeskrivelse.md` – produktet, datamodellen, API-et og byggeplanen med faser og porter.
4. `docs/fremdrift.md` – hvor langt vi har kommet. Oppdater den underveis.

## Ufravikelige regler

Disse kan bare endres av Alex, og bare ved en ny oppføring i `docs/beslutninger.md`.

- **SQL:** bare én `SELECT`/`WITH`-setning per spørring, kontrollert med sqlglot. Parametere bindes alltid; ingen strengsammensetting av SQL med brukerdata, aldri.
- **Tilgang:** brukeren får tilgang til en godkjent spørring, aldri til tabeller. API-et leser med en tjenestekonto som bare kan lese.
- **Retning:** API-et åpner aldri forbindelser ut av sikker sone. Ingen kall hjem, ingen telemetri, ingen eksterne nettressurser ved kjøring. Alt skal kunne installeres og kjøres uten internett. Regelen gjelder API-et og alt i sikker sone. Tillegget på laptopen kan laste `office.js` fra Microsoft og logge inn mot identitetsleverandøren, ikke noe annet (B18).
- **Revisjonslogg:** bare tillegg, med hash-kjede. Resultatdata lagres aldri.
- **Data:** bare syntetiske data i repoet, tester og eksempler. Fødselsnumre følger Tenor-konvensjonen (måned + 80) som i kontoscript.
- **Hemmeligheter:** aldri i koden eller i git. Les fra miljøvariabler; `.env` står i `.gitignore`.
- **Publiserte spørringsversjoner** er låst. En endring gir en ny versjon.

## Konvensjoner

- **Språk:** domenebegreper på norsk, som i kontoscript (`sporring`, `kjoring`, `nokkel`, `tilgang`). Identifikatorer bruker bare ASCII: `sporring`, ikke `spørring`. Tekst brukeren ser er på norsk bokmål med æøå.
- **Python:** FastAPI, SQLAlchemy Core, Alembic, pytest. Typehint overalt. Kjør `ruff` og `pytest` før commit.
- **TypeScript:** Office.js-tillegget og admin-web med Vite. Kjør lint og tester før commit.
- **API:** alle ruter under `/api/v1/`. Endringer som bryter med eksisterende klienter krever ny versjon.
- **Migreringer:** skrives slik at forrige og ny versjon av API-et kan kjøre samtidig (først utvid, så stram inn i en senere versjon).
- **Koblinger:** all plattformspesifikk kode ligger i `api/app/koblinger/`. Resten av koden kjenner bare grensesnittet (se `docs/arkitektur.md`).
- **Tester:** hver ny funksjon har tester. Sikkerhetsreglene over har egne tester (SQL-injeksjon, ulovlige setninger, tilgang nektet, logg kan ikke endres). Tester mot Databricks hoppes over automatisk når `DATABRICKS_*`-miljøvariablene mangler. Tester skal ikke være avhengige av miljøet de kjøres i. Før du sier at pytest er grønn, kjør den som CI gjør: `uv sync --frozen --all-extras` og bare `DATASHEET_TEST_*` satt.

## Arbeidsflyt med git

- **Én branch per fase**, laget fra oppdatert `main`:
  `fase-0-fundament`, `fase-1-sporringsmotor`, `fase-2-excel-tillegg`, `fase-3-admin-styring`, `fase-4-sikkerhet-leveranse`.
- **Commit ofte**, i små, avsluttede steg som hver for seg bygger og består testene. Én commit per logisk endring, ikke én stor commit per fase.
- **Commit-meldinger** på norsk, i imperativ, slik som i kontoscript: `Legg til hash-kjede i revisjonsloggen`, `Avvis SQL med flere setninger`. Første linje under 72 tegn; forklar *hvorfor* i brødteksten når det ikke er opplagt.
- **Forfatter:** bruk git-identiteten som allerede er satt på maskinen (`git config user.name` og `user.email`). Ikke endre den. Mangler den, stopp og spør Alex. GitHub-brukeren er `alexD1990`.
- **Ingen spor av verktøyet:** ikke legg til `Co-Authored-By`-linjer, «Generated with Claude Code» eller lignende i commits, PR-er, kode eller dokumentasjon.
- **Ikke merge til `main` og ikke push** før Alex ber om det. Når en fase er ferdig, si fra og oppsummer.

## Slik jobber du med en fase

1. Les dokumentene over og fasens sjekkliste og port i prosjektbeskrivelsen.
2. Lag fasebranchen fra `main`.
3. Skriv en kort plan i `docs/fremdrift.md` under fasen før du koder.
4. Jobb deg gjennom sjekklisten. Commit etter hvert steg og hak av i `docs/fremdrift.md`.
5. Avvik fra planen eller nye beslutninger: noter dem i `docs/fremdrift.md`. Er det en beslutning som påvirker senere faser, foreslå en ny oppføring i `docs/beslutninger.md` og spør Alex.
6. Fasen er ferdig når porten er oppfylt, alle tester er grønne og `docker compose up` fortsatt virker. Skriv en kort oppsummering i `docs/fremdrift.md` og si fra.

Er du usikker på noe som ikke kan sjekkes i koden eller dokumentene, spør heller enn å gjette.
