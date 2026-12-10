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
5. Tilgangssjekk, i denne rekkefølgen (`api/app/kjoring.py`):

   | Sjekk | Svar | Logges |
   | --- | --- | --- |
   | Spørringen har en publisert versjon | 404 | nei, det finnes ingen versjon å logge mot |
   | Under `DATASHEET_MAKS_AVVISTE_PER_TIME` avviste forsøk (standard 3 × grensen for kjøringer) | 429 | det første forsøket over grensen logges som `avvist` med grunnen; resten logges ikke før timen er omme |
   | Minst én av gruppene har tilgang | 403 | `avvist` |
   | Dataklassen står i `DATASHEET_TILLATTE_DATAKLASSER` (B12) | 403 | `avvist` |
   | Under `DATASHEET_MAKS_KJORINGER_PER_TIME` kjøringer (`ok`, `feil`, `tidsavbrudd`) siste time | 429 | `avvist` |
   | Riktig endepunkt for typen (berikelse eller skjema) | 400 | `avvist` |
   | Formål fylt ut, hvis tilgangen krever det | 400 | `avvist` |
   | Parametere stemmer med de erklærte, med riktig type; `nokler` og `bruker` kan ikke settes | 400 | `avvist` |

   Alle avviste forsøk logges med grunnen (`kjoring.grunn`), meldingen brukeren fikk. Grensene regnes over siste time (glidende), per `bruker_id`.

   Med flere grupper (B16) er radgrensen den høyeste, og formål kreves hvis minst én av gruppene krever det.
6. Nøklene valideres og normaliseres (MOD11, formater, Tenor og D-nummer). Duplikater fjernes. Ugyldige nøkler returneres med grunn og sendes aldri til databasen. Høyst `DATASHEET_MAKS_NOKLER` per kall.
7. SQL-en kontrolleres på nytt med sqlglot i koblingens dialekt. `:bruker` fylles alltid av API-et med `bruker_id`.
8. Koblingen kjører den publiserte SQL-en med tjenestekontoen: skrivebeskyttet transaksjon, bundne parametere, tidsavbrudd (`DATASHEET_TIDSAVBRUDD_S`), én rad mer enn radgrensen for å se om svaret er avkortet, og kjørings-ID som merkelapp.
9. Kjøringen skrives til revisjonsloggen **før** svaret gis: uten loggrad, ingen data. Tidsavbrudd og feil fra plattformen logges også. Resultatet lagres aldri.
10. Svaret har `kjoring_id`, `kolonner`, `rader`, `antall_rader`, `avkortet` og for berikelser `ugyldige_nokler`. Den første kolonnen er `nokkel`, og tillegget legger de nye kolonnene ved riktig rad.

`POST /api/v1/kjor/{id}` (hent data med parameterskjema) følger samme flyt uten nøkkelliste.

## Flyt: en ny spørring

1. Analytikeren skriver SQL, parametere, nøkkeltype og dataklasse i admin-web og testkjører med lav radgrense. Testkjøringer logges.
2. Hun sender versjonen til godkjenning.
3. Dataansvarlig ser SQL, testresultat og foreslåtte grupper, og godkjenner eller avviser.
4. Godkjent versjon publiseres og låses. Den forrige publiserte versjonen trekkes automatisk.

## Revisjonsloggen

Tabellen `kjoring` tar bare imot nye rader: triggere stopper `UPDATE`, `DELETE` og `TRUNCATE`, og API-ets databasebruker har bare `SELECT` og `INSERT` (B9). I tillegg er radene lenket i en hash-kjede (`api/app/logg.py`).

`hash` er HMAC-SHA256 med nøkkelen i `DATASHEET_LOGG_HMAC_NOKKEL` (B15), over kanonisk JSON (sorterte nøkler, ingen mellomrom, UTF-8) av:

| Felt | Merknad |
| --- | --- |
| `v` | versjonen av utvalget, nå `2`; lagret i `kjoring.hash_versjon`. Verifiseringen avviser versjoner den ikke kjenner, også `1` (ren SHA-256 uten nøkkel, bare brukt under utviklingen) |
| `kjoring_id`, `bruker_id`, `bruker`, `versjon_id`, `formaal`, `status` | som lagret |
| `tid` | satt av API-et, UTC med mikrosekunder |
| `parametre` | normaliserte verdier, alle som tekst (B14-utkast: også nøklene) |
| `antall_rader`, `varighet_ms` | null når kjøringen ikke ble gjort |
| `sql_hash` | SHA-256 av `sporring_versjon.sql`, uansett status. Kan sjekkes mot versjonen; merkelappen og bolkene koblingen legger til, er ikke med |
| `grunn` | grunnen til at forsøket ble avvist, eller null |
| `forrige_hash` | `hash` på raden før, 64 nuller for den første |

Skriving skjer etter tur med `pg_advisory_xact_lock`, så flere API-kopier ikke forgrener kjeden; `UNIQUE (forrige_hash)` stopper det uansett. `GET /api/v1/styring/logg/verifiser` (bare for `DATASHEET_STYRING_GRUPPER`) går gjennom kjeden og finner endrede, slettede og innsatte rader.

**Nøkkelen** kommer fra kundens hemmelighetslager gjennom miljøet, aldri fra metadatabasen, og API-et starter ikke uten den. Den som eier metadatabasen, men ikke har nøkkelen, kan ikke endre, sette inn eller legge til rader uten at verifiseringen oppdager det.

**Begrensning:** kjeden alene oppdager ikke at de *siste* radene er slettet, og den som har både databasen og nøkkelen, kan skrive om kjeden. Derfor skal kontrollpunkter (antall rader og siste hash) sendes jevnlig til kundens egen logginnsamling i sikker sone (B15, fase 3 eller 4), og kjeden deles i perioder med avsluttende kontrollpunkt (B14, før piloten).

## Koblinger

All plattformspesifikk kode ligger i `api/app/koblinger/`. Hver kobling implementerer samme grensesnitt:

| Ansvar | Hva det betyr |
| --- | --- |
| Pålogging | Adressen med tjenestekontoen leses fra miljøvariabelen koblingens `hemmelighet_ref` peker på. Navnet må starte med `DATASHEET_KOBLING_`, så en kobling aldri kan peke på andre hemmeligheter (som metadatabasens) |
| Dialekt | Hvilken sqlglot-dialekt SQL-en kontrolleres med |
| Binding | Postgres: nøkkellisten som én matrise, `= ANY(:nokler)`. Databricks: `IN (:nokler)`, skrevet om med sqlglot til bundne parametere i bolker på 1000. SQL-kontrollen krever riktig form for dialekten |
| Grenser | Postgres: `SET TRANSACTION READ ONLY` og `statement_timeout` for transaksjonen. Databricks: `STATEMENT_TIMEOUT` (skrivebeskyttelsen ligger i tjenestekontoens rettigheter) |
| Merking | Postgres: `application_name = datasheet:<kjoring_id>`. Databricks: kommentar først i SQL-en, synlig i spørringshistorikken |

**Hemmeligheter i adressen** (passord, Databricks-token) havner aldri i feilmeldinger, loggen eller `repr`: hemmeligheten må stå som passord i adressen (som SQLAlchemy skjuler), en adresse som ikke kan tolkes gir en melding uten adressen, og alle feil fra driveren vaskes for hemmeligheten før de logges. Tokenet i adressen er bare for utvikling; mot ekte arbeidsområder brukes OAuth M2M (B17).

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
