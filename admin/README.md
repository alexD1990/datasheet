# admin

Admin-web og styringsflate for Datasheet (TypeScript, Vite, CodeMirror 6). Bygges inn i
`datasheet-api`-bildet (eget Node 22-steg i `api/Dockerfile`) og serveres av API-et under
`/admin/` (B5). Ingen CDN og ingen eksterne skrifter; nettleseren snakker bare med API-et og
identitetsleverandøren (se CSP-en i `api/app/adminweb.py`).

| Rolle | Sider |
| --- | --- |
| analytiker | Spørringer, ny spørring, utkast med SQL-editor, parametere og nøkkeltype, testkjøring, send til godkjenning |
| dataansvarlig | Til godkjenning (SQL, testkjøring og foreslåtte grupper side om side), tilganger, avvik, overvåkede nøkler |
| styring | Logg (søk, filter, CSV-eksport), verifisering, statistikk, avvik, styringslogg |

Rollene kommer fra `DATASHEET_ANALYTIKER_GRUPPER`, `DATASHEET_DATAANSVARLIG_GRUPPER` og
`DATASHEET_STYRING_GRUPPER`. API-et håndhever dem; menyen viser bare det rollen kan bruke.

**Påloggingen** er den samme koden som i Excel-tillegget. Admin-web importerer den direkte fra
`addin/src/palogging` (aliaset `@tillegg` i `vite.config.ts` og `tsconfig.json`), i stedet for å
kopiere den. Oppsettet leses fra `/admin/oppsett.json`, som API-et lager fra
`DATASHEET_ADMIN_*`-variablene. Keycloak-klienten heter `datasheet-admin`.

## Utvikling

Maskinen har Node 20; verktøyene kjøres med Node 22 i Docker (som for tillegget):

```bash
bash ../addin/scripts/node22.sh npm ci
bash ../addin/scripts/node22.sh sh -c "npx eslint . && npx tsc --noEmit && npx vitest run && npm run build"
```

`npm run dev` starter Vite på http://localhost:3100 med `/api` og `/admin/oppsett.json` sendt
videre til API-et på port 8000.

## Porttesten (Playwright)

Mot compose, der API-et serverer admin-web på http://localhost:8000/admin/:

```bash
docker compose -f ../deploy/docker-compose.yml --env-file ../deploy/.env up -d --build --wait
npx playwright test
```

Testen går gjennom hele flyten: analytiker lager en berikelse, testkjører og sender; dataansvarlig
godkjenner og gir saksbehandlere tilgang; saksbehandler kjører via API-et; dataansvarlig finner
kjøringen i loggen, eksporterer CSV, verifiserer kjedene, behandler avviket og ser at søkene er
logget. Til slutt trekkes spørringen igjen, så katalogen er som før.
