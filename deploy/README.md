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

Alle porter er bare åpne på 127.0.0.1. Stopp med `docker compose -f deploy/docker-compose.yml down`
(legg til `-v` for å slette dataene).

## Uten internett

Når bildene er bygd, trenger miljøet ikke nett. `uten-nett.yml` kjører alt på et internt nett uten vei
ut, så det kan sjekkes (se kommentaren i filen).
