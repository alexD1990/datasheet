# Arkitektur

Datasheet er tre containere og en database. Nesten all logikk ligger i API-et, som står i kundens sikre sone. Bare svar på godkjente spørringer går ut til saksbehandlerens laptop.

## Oversikt

```
 Vanlig nett                          │  Sikker sone
                                      │
 ┌──────────────┐  HTTPS + Entra-token│  ┌────────────────────────────────────┐
 │ Excel        │ ── via kundens ─────┼─►│ datasheet-api                      │
 │ + tillegg    │    sikre inngang    │  │ tilgang, spørringer, koblinger,    │
 └──────┬───────┘                     │  │ logg; serverer også admin-web      │
        │ laster tilleggsfilene       │  └──┬──────────────┬──────────────────┘
 ┌──────▼───────┐                     │     │              │ tjenestekonto, kun lesing
 │ addin-web    │ statiske filer,     │  ┌──▼──────────┐ ┌─▼──────────────────┐
 │              │ ingen data          │  │ Metadata    │ │ Kundens datavarehus│
 └──────────────┘                     │  │ (Postgres)  │ │ Databricks, Postgres│
                                      │  └─────────────┘ └────────────────────┘
 Entra ID (pålogging, MFA)            │  Analytiker og dataansvarlig bruker
                                      │  admin-web fra nettleseren i VDI
```

| Del | Ansvar | Kjører |
| --- | --- | --- |
| `datasheet-api` | Tokenkontroll, tilgang, katalog, godkjenning, kjøring via koblinger, revisjonslogg. Serverer admin-web og styringsflate | Sikker sone |
| Metadata-Postgres | Spørringer, versjoner, parametere, tilganger, koblinger, kjøringslogg, avvik | Sikker sone |
| `addin-web` | Tilleggets HTML/JS. Ingen data, ingen hemmeligheter | Vanlig nett |
| Excel-tillegget | Det saksbehandleren bruker. Rulles ut via Microsoft 365-admin | Laptop |

API-et er tilstandsløst og kan kjøres i flere kopier.

## Flyt: saksbehandleren beriker en kolonne

1. Hun markerer en kolonne og høyreklikker. Tillegget gjenkjenner nøkkeltypen (fnr, orgnr, kontonr) og henter `GET /api/v1/katalog?nokkeltype=…`.
2. Hun velger en berikelse og fyller inn formål eller saksnummer.
3. Tillegget henter et Entra-token (single sign-on) og sender `POST /api/v1/berik/{id}` med nøklene.
4. API-et kontrollerer tokenet og leser gruppene.
5. Tilgangssjekk: har en av gruppene tilgang, er formål fylt ut, er dataklassen tillatt, er antallet under radgrensen?
6. Nøklene valideres og normaliseres (MOD11, formater). Ugyldige nøkler merkes og sendes ikke til databasen.
7. Koblingen kjører den publiserte SQL-en med tjenestekontoen: bundne parametere, tidsavbrudd, kjørings-ID som merkelapp.
8. Kjøringen skrives til revisjonsloggen (hvem, versjon, parametere, formål, antall rader, varighet, hash). Resultatet lagres ikke.
9. Svaret returneres med kolonnen `nokkel`, og tillegget legger de nye kolonnene ved riktig rad.

`POST /api/v1/kjor/{id}` (hent data med parameterskjema) følger samme flyt uten nøkkelliste.

## Flyt: en ny spørring

1. Analytikeren skriver SQL, parametere, nøkkeltype og dataklasse i admin-web og testkjører med lav radgrense. Testkjøringer logges.
2. Hun sender versjonen til godkjenning.
3. Dataansvarlig ser SQL, testresultat og foreslåtte grupper, og godkjenner eller avviser.
4. Godkjent versjon publiseres og låses. Den forrige publiserte versjonen trekkes automatisk.

## Koblinger

All plattformspesifikk kode ligger i `api/app/koblinger/`. Hver kobling implementerer samme grensesnitt:

| Ansvar | Hva det betyr |
| --- | --- |
| Pålogging | Koble til plattformen med tjenestekontoen (Postgres: bruker/passord fra miljø; Databricks: service principal med OAuth M2M) |
| Dialekt | Hvilken sqlglot-dialekt SQL-en kontrolleres med |
| Binding | Binde vanlige parametere og nøkkellisten (Postgres: `= ANY(:nokler)`; andre: bolker eller midlertidig tabell) |
| Grenser | Tidsavbrudd, radgrense og eventuell kostnadsgrense på plattformens måte |
| Merking | Sende kjørings-ID som merkelapp der plattformen støtter det |

Første versjon: `postgres` og `databricks` (B4). En ny kobling skal ikke kreve endringer utenfor `koblinger/` og registreringen av den.

## Drift

| Miljø | Hvordan | Fra fase |
| --- | --- | --- |
| Utvikling og demo | `docker compose up`: API, metadata-Postgres, demo-varehus (Postgres), Keycloak, addin-web | 0 |
| Pilot og produksjon | Helm-chart for kundens Kubernetes; Azure Container Apps som alternativ | 4 |

Alt som skiller kundene er konfigurasjon (koblinger, adresser, Entra-oppsett), lest fra miljøvariabler og kundens hemmelighetslager. Samme bilder overalt.

## Versjoner og oppdatering

```
git tag vX.Y.Z og push
  → GitHub Actions: tester (også oppgradering fra forrige versjon), bygg, signer, SBOM
  → privat register (lesenøkkel per kunde) + GitHub Release med endringslogg og frakoblet pakke
  → kunden henter inn i internt register, tester, endrer versjonsnummer i produksjon
  → Alembic-jobb oppdaterer metadatabasen før nye containere starter
```

- Migreringer virker med forrige og ny versjon samtidig, så oppdatering skjer uten nedetid og kan rulles tilbake.
- Tillegget oppdateres når `addin-web` oppdateres. Manifestet rulles ut på nytt bare når det endres.
- API-et støtter forrige versjon av tillegget i en periode (`/api/v1/`).
