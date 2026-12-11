# addin

Excel-tillegget (Office.js, TypeScript, Vite) og `addin-web`, containeren som serverer det.

## Oppbygning

| Mappe/fil | Innhold |
|---|---|
| `src/excel/` | `ExcelFlate`: all Excel-kode bak ett grensesnitt. `office.ts` er den ekte (Office.js), `falsk.ts` en arbeidsbok i minnet for tester og nettleservarianten. |
| `src/palogging/` | `Palogging`: Keycloak (OIDC med PKCE) og Entra ID (Nested App Authentication med MSAL). `oppsett.json` velger. |
| `src/rute.ts` | Oppgaveruten: «Hent data», «Berik kolonne» og «Oppdater». |
| `src/berik.ts`, `src/nokkeltyper.ts`, `src/skjema.ts` | Gjenkjenning av nøkkeltype, kobling via `nokkel`, parameterskjema og validering. |
| `taskpane.html` | Oppgaveruten i Excel. Laster `office.js` fra Microsofts CDN; alt annet er pakket med. |
| `palogging.html` | Siden innloggingen kommer tilbake til (sprettoppvindu eller Office-dialog). |
| `nettleser.html` | Nettleservarianten: oppgaveruten med en falsk arbeidsbok. Bare for utvikling og Playwright; ikke med i bildet. |
| `manifest/manifest.mal.xml` | Manifestet med plassholderen `${DATASHEET_ADDIN_URL}`. |
| `docker/` | nginx-malen (CSP) og oppstartsskriptet som lager `oppsett.json` og `manifest.xml` fra miljøet. |

## Utvikling

Node 22 (`.nvmrc`). Har maskinen en eldre Node, kjør verktøyene i Docker med
`bash scripts/node22.sh <kommando>`, f.eks. `bash scripts/node22.sh npx vitest run`.

```bash
npm ci
npm run dev           # http://localhost:3000/nettleser.html (krever compose-miljøet)
npm run lint && npm run typecheck && npm test
npx playwright test   # mot compose: docker compose -f ../deploy/docker-compose.yml up -d --build
```

`public/oppsett.json` peker på compose-miljøet (API på 8000, Keycloak på 8080).

**Eget oppsett lokalt (f.eks. Entra):** finnes `addin/oppsett.local.json`, serverer `npm run dev` den som
`/oppsett.json` i stedet. Filen står i `.gitignore` og i `.dockerignore`, og leses ved hvert kall.
Samme format som `public/oppsett.json`; for Entra: `{"api": "http://localhost:8000", "palogging": "entra",
"entra": {"klientId": "…", "autoritet": "https://login.microsoftonline.com/<tenant-id>", "apiScope": "api://<api-klient-id>/Datasheet.Kjor"}}`.
Slett filen, så virker alt som før. Playwright ser bort fra filen (`DATASHEET_LOKALT_OPPSETT=0`), men gjenbruker
en Vite-server som allerede går på port 3000; stopp den først. Se `deploy/README.md`, «Testmiljø med Entra».

HTTPS (nødvendig for Excel): sett `DATASHEET_TLS_SERTIFIKAT` og `DATASHEET_TLS_NOKKEL` til et
sertifikat Windows stoler på, og lag manifestet med `node scripts/lag-manifest.mjs https://localhost:3000`.

## addin-web

Bildet bygger tillegget i et eget steg og serverer det med nginx på port 8080. Ved oppstart lages
`/oppsett.json`, `/manifest.xml` og CSP-en fra miljøvariablene (alle verdier sjekkes):

| Variabel | Eksempel |
|---|---|
| `DATASHEET_ADDIN_URL` | `https://datasheet.kunde.no` |
| `DATASHEET_API_URL` | `https://datasheet-api.kunde.no` |
| `DATASHEET_PALOGGING` | `keycloak` eller `entra` |
| `DATASHEET_OIDC_UTSTEDER`, `DATASHEET_OIDC_KLIENT_ID`, `DATASHEET_OIDC_SCOPE` | Keycloak |
| `DATASHEET_ENTRA_KLIENT_ID`, `DATASHEET_ENTRA_AUTORITET`, `DATASHEET_ENTRA_API_SCOPE` | Entra ID |
| `DATASHEET_MAKS_NOKLER_PER_KALL` | `5000` |

CSP-en tillater bare egne filer, `office.js` fra `https://appsforoffice.microsoft.com`, og kall til
API-et og innloggingen. Helsesjekk: `GET /helse`. API-et må ha addin-web i `DATASHEET_CORS_OPPHAV`.
