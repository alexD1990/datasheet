# datasheet-api

FastAPI-tjenesten som står i kundens sikre sone. Alle ruter ligger under `/api/v1/`.

| Rute | Hva |
| --- | --- |
| `GET /api/v1/helse` | 200 når metadatabasen svarer, ellers 503 |
| `GET /api/v1/meg` | Kontrollerer tokenet og returnerer `bruker_id` (stabil), `bruker`, `navn` og `grupper` |
| `GET /api/v1/katalog` | Publiserte spørringer brukeren har tilgang til; `?nokkeltype=fnr\|orgnr\|kontonr` gir berikelsene for en nøkkeltype |
| `GET /api/v1/katalog/{id}` | Én spørring med parameterskjemaet; 404 hvis den ikke finnes eller brukeren ikke har tilgang |
| `POST /api/v1/kjor/{id}` | Kjører en spørring med parameterskjema: `{"parametre": {...}, "formaal": "..."}` |
| `POST /api/v1/berik/{id}` | Beriker en nøkkelliste: `{"nokler": [...], "parametre": {...}, "formaal": "..."}`; svaret har `ugyldige_nokler` |
| `GET /api/v1/styring/logg/verifiser` | Sjekker hash-kjeden i revisjonsloggen. Bare for gruppene i `DATASHEET_STYRING_GRUPPER` |
| `GET /api/v1/openapi.json` | API-beskrivelse. Swagger UI er slått av fordi den henter filer fra nettet |

Svar på `kjor` og `berik`: `kjoring_id`, `kolonner`, `rader`, `antall_rader`, `avkortet`. Avviste
forsøk gir `{"detail": "...", "kjoring_id": "..."}` med 400, 403, 429, 502 eller 504, og logges.
Flyten og rekkefølgen på sjekkene står i `docs/arkitektur.md`.

## Oppsett

| Variabel | Standard | Hva |
| --- | --- | --- |
| `DATASHEET_METADATA_URL` | (kreves) | Metadatabasen, som `datasheet_api` (B9) |
| `DATASHEET_OIDC_ISSUER`, `DATASHEET_OIDC_AUDIENCE` | (kreves), `datasheet-api` | Tokenkontroll |
| `DATASHEET_OIDC_JWKS_URL` eller `DATASHEET_OIDC_JWKS_FIL` | | Nøkkelsettet |
| `DATASHEET_OIDC_BRUKER_CLAIM`, `DATASHEET_OIDC_BRUKER_ID_CLAIM`, `DATASHEET_OIDC_GRUPPE_CLAIM` | `preferred_username`, `oid`/`sub`, `groups` | Claims |
| `DATASHEET_LOGG_HMAC_NOKKEL` | (kreves, minst 32 tegn) | Nøkkelen til HMAC i hash-kjeden (B15). Fra hemmelighetslageret; uten den starter ikke API-et |
| `DATASHEET_TILLATTE_DATAKLASSER` | tom: ingen kjøringer | Dataklasser kanalen er godkjent for (B12), kommaseparert |
| `DATASHEET_CORS_OPPHAV` | tom: ingen | Opphav som får kalle API-et fra nettleseren (addin-web), kommaseparert. Bare `https://vert[:port]`; jokertegn og stier avvises |
| `DATASHEET_STYRING_GRUPPER` | tom: ingen | Grupper som får bruke `/styring/`, kommaseparert |
| `DATASHEET_MAKS_KJORINGER_PER_TIME` | 200 | Per bruker: kjøringer med status `ok`, `feil` eller `tidsavbrudd` siste time |
| `DATASHEET_MAKS_AVVISTE_PER_TIME` | 3 × grensen over | Per bruker: avviste forsøk siste time. Over grensen logges ett forsøk til, så avvises resten uten loggrad |
| `DATASHEET_MAKS_NOKLER` | 5000 | Nøkler per berikelse |
| `DATASHEET_TIDSAVBRUDD_S` | 30 | Per kjøring |
| `DATASHEET_KOBLING_<NAVN>` | | Adressen til en datakilde med lesebruker; navnet står i koblingens `hemmelighet_ref` |

## Utvikling

```bash
cd api
uv sync                     # lager .venv med Python 3.12 (--extra databricks for Databricks)
uv run ruff check . && uv run ruff format --check .
uv run pytest
```

Oppsettet leses fra miljøvariabler med prefikset `DATASHEET_` (se `app/config.py` og `.env.example`).
Tester som trenger databaser, hoppes over når `DATASHEET_TEST_*` mangler; start dem med
`docker compose -f ../deploy/docker-compose.yml up -d metadata varehus`.

Start lokalt: `uv run uvicorn --factory app.main:lag_app --reload`.

Etter endringer i avhengighetene: `uv lock`, og eksporter `requirements.lock` med kommandoen øverst
i filen. En test sjekker at låsefilen har alt `pyproject.toml` krever.
