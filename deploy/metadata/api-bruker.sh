#!/bin/sh
# Lager innloggingen API-et bruker mot metadatabasen (B9). Rettighetene gis av migreringen 0002.
# Kjøres av Postgres-containeren første gang databasen opprettes. Passordet kommer fra miljøet.
set -eu
: "${DATASHEET_API_DB_PASSORD:?Sett DATASHEET_API_DB_PASSORD}"
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
     -v passord="$DATASHEET_API_DB_PASSORD" <<'EOSQL'
CREATE ROLE datasheet_api LOGIN PASSWORD :'passord'
    NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS;
COMMENT ON ROLE datasheet_api IS 'API-et. Eier ingenting; bare SELECT/INSERT på kjoring (B9).';
EOSQL
