# Migreringer for metadatabasen

Alembic-migreringer. Konfigurasjonen ligger i `api/alembic.ini`; adressen leses fra `DATASHEET_METADATA_URL`.

```bash
cd api
uv run alembic upgrade head     # opp
uv run alembic downgrade base   # helt ned (bare i utvikling)
```

Migreringene kjører som **eieren** av skjemaet. API-et kjører som `datasheet_api`, som ikke eier noe (B9,
migrering `0002`). Sett `DATASHEET_METADATA_URL` til eierens adresse når du kjører alembic.

I docker compose kjører tjenesten `migrering` `alembic upgrade head` før API-et starter (B6).

**Regel:** en migrering skal virke med både forrige og ny versjon av API-et. Utvid først (nye kolonner
som kan være tomme, nye tabeller), og stram inn i en senere versjon når ingen gammel versjon kjører.
