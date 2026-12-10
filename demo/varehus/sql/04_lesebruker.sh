#!/bin/sh
# Lesebrukeren Datasheet kobler til med (B1): kan bare lese views i skjemaet datasheet.
# Passordet kommer fra miljøet, aldri fra filen.
set -eu
: "${DATASHEET_LESER_PASSORD:?Sett DATASHEET_LESER_PASSORD}"

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
     -v passord="$DATASHEET_LESER_PASSORD" <<'EOSQL'
-- Ingen standardrettigheter for alle brukere: ikke public-skjemaet, ikke midlertidige tabeller.
REVOKE ALL ON SCHEMA public FROM PUBLIC;
SELECT format('REVOKE ALL ON DATABASE %I FROM PUBLIC', current_database()) \gexec

CREATE ROLE datasheet_leser LOGIN PASSWORD :'passord'
    NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS
    CONNECTION LIMIT 20;
COMMENT ON ROLE datasheet_leser IS 'Tjenestekonto for Datasheet. Kan bare lese skjemaet datasheet.';

SELECT format('GRANT CONNECT ON DATABASE %I TO datasheet_leser', current_database()) \gexec
GRANT USAGE ON SCHEMA datasheet TO datasheet_leser;
GRANT SELECT ON ALL TABLES IN SCHEMA datasheet TO datasheet_leser;

-- Ekstra sperrer i tillegg til rettighetene over.
ALTER ROLE datasheet_leser SET default_transaction_read_only = on;
ALTER ROLE datasheet_leser SET statement_timeout = '30s';
EOSQL
