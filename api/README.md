# datasheet-api

FastAPI-tjenesten som står i kundens sikre sone. Alle ruter ligger under `/api/v1/`.

| Rute | Hva |
| --- | --- |
| `GET /api/v1/helse` | 200 når metadatabasen svarer, ellers 503 |
| `GET /api/v1/meg` | Kontrollerer tokenet og returnerer `bruker_id` (stabil), `bruker`, `navn` og `grupper` |
| `GET /api/v1/openapi.json` | API-beskrivelse. Swagger UI er slått av fordi den henter filer fra nettet |

## Utvikling

```bash
cd api
uv sync                     # lager .venv med Python 3.12
uv run ruff check . && uv run ruff format --check .
uv run pytest
```

Oppsettet leses fra miljøvariabler med prefikset `DATASHEET_` (se `app/config.py` og `.env.example`).
Tester som trenger databaser, hoppes over når `DATASHEET_TEST_*` mangler; start dem med
`docker compose -f ../deploy/docker-compose.yml up -d metadata varehus`.

Start lokalt: `uv run uvicorn --factory app.main:lag_app --reload`.
