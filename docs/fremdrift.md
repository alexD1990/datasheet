# Fremdrift

Oppdateres underveis i hver fase: plan før koding, hak av etter hvert steg, avvik og oppsummering til slutt. Sjekklistene og portene står i `docs/prosjektbeskrivelse.md`.

## Fase 0 – Fundament

Status: pågår (branch `fase-0-fundament`)

Første steg i fasen:
- [x] `git init`, `.gitignore` (inkludert `.env`), og flytt `Datasheet – prosjektbeskrivelse og byggeplan.md` til `docs/prosjektbeskrivelse.md` med `git mv` etter første commit
- [ ] Bygg-pipeline i GitHub Actions som kjører tester og lager versjonerte containerbilder (signering og SBOM kan komme i fase 4, men strukturen legges nå)

### Plan

Bilder låses til faste versjoner: `postgres:17.7-alpine`, `quay.io/keycloak/keycloak:26.4.7`, `python:3.12.12-slim`, `nginxinc/nginx-unprivileged:1.28.2-alpine3.23`.

- [x] Rydd prosjektbeskrivelsen så den stemmer med B1–B8
- [x] Repostruktur med README i mapper som fylles senere
- [x] API-skjelett: FastAPI, `pyproject.toml`, ruff, pytest, oppsett fra miljøvariabler, `.env.example`
- [ ] `GET /api/v1/helse` (metadatabasen svarer)
- [x] `GET /api/v1/meg` med tokenkontroll mot Keycloak; nøkkelsett mellomlagres og kan leses fra fil (B3)
- [x] Metadataskjema i Alembic: sju tabeller, `dataklasse`, `kjoring_id` (UUID), hash-felter, trigger som avviser UPDATE/DELETE på `kjoring`, migrering opp og ned
- [x] Demo-varehus: eget Postgres-bilde, generator og `norsk.py` fra kontoscript, views i skjema `datasheet`, lesebruker
- [x] Keycloak med realm som importeres ved oppstart, tre testbrukere i hver sin gruppe, grupper i tokenet
- [ ] `addin-web` med statisk plassholderside
- [ ] `deploy/docker-compose.yml` med helsesjekker; migreringsjobb før API-et
- [ ] Tester: API, migreringer, uforanderlig logg, lesebrukerens rettigheter, Databricks-tester som hoppes over
- [ ] CI i `.github/workflows/` med plassholdere for signering, SBOM og oppgraderingstest
- [ ] Røyktest `deploy/roykttest.sh`
- [ ] Kjør porten: `docker compose up`, røyktest, `ruff`, `pytest`

### Valg tatt underveis

### Foreslåtte beslutninger

### Avvik

### Oppsummering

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
