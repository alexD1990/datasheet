#!/usr/bin/env bash
# Røyktest for fase 0: starter docker compose, venter på helsesjekkene, henter et token for
# saksbehandler fra Keycloak, kaller /api/v1/meg og sjekker at gruppen kommer tilbake.
#
#   bash deploy/roykttest.sh          # lar miljøet kjøre videre etterpå
#   bash deploy/roykttest.sh --ned    # stopper miljøet til slutt (beholder dataene)
#
# Bruker deploy/.env hvis den finnes, ellers deploy/.env.example (bare falske testverdier).
set -euo pipefail

MAPPE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENV_FIL="$MAPPE/.env"
[[ -f "$ENV_FIL" ]] || ENV_FIL="$MAPPE/.env.example"

API="http://localhost:8000"
KEYCLOAK="http://localhost:8080"
ADDIN="http://localhost:8081"
TJENESTER=(metadata varehus keycloak api addin-web)
VENT_SEKUNDER=${VENT_SEKUNDER:-240}

dc() { docker compose -f "$MAPPE/docker-compose.yml" --env-file "$ENV_FIL" "$@"; }
ok() { printf '  \033[32mOK\033[0m   %s\n' "$1"; }
feil() {
    printf '  \033[31mFEIL\033[0m %s\n' "$1" >&2
    dc ps -a >&2 || true
    exit 1
}

# Leser én verdi fra env-filen uten å kjøre filen som skript.
env_verdi() { sed -n "s/^$1=//p" "$ENV_FIL" | tail -n1; }

if [[ "${1:-}" == "--ned" ]]; then
    trap 'echo "Stopper miljøet"; dc stop >/dev/null' EXIT
fi

echo "Starter docker compose ($(basename "$ENV_FIL"))"
if ! utdata=$(dc up -d --build --quiet-pull 2>&1); then
    printf '%s\n' "$utdata" >&2
    feil "docker compose up feilet"
fi

echo "Venter på helsesjekkene (inntil ${VENT_SEKUNDER}s)"
frist=$((SECONDS + VENT_SEKUNDER))
while :; do
    alle_friske=1
    for t in "${TJENESTER[@]}"; do
        id=$(dc ps -q "$t")
        helse=$([[ -n "$id" ]] && docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$id" || echo mangler)
        [[ "$helse" == "unhealthy" || "$helse" == "exited" ]] && feil "$t er $helse"
        [[ "$helse" == "healthy" ]] || alle_friske=0
    done
    [[ $alle_friske == 1 ]] && break
    ((SECONDS < frist)) || feil "tjenestene ble ikke friske innen ${VENT_SEKUNDER}s"
    sleep 3
done
ok "alle tjenester er friske: ${TJENESTER[*]}"

[[ "$(dc ps -a --format '{{.State}} {{.ExitCode}}' migrering)" == "exited 0" ]] || feil "migreringen gikk ikke gjennom"
ok "migreringen gikk gjennom"

svar=$(curl -sf "$API/api/v1/helse") || feil "/api/v1/helse svarer ikke"
[[ "$svar" == *'"status":"ok"'* ]] || feil "/api/v1/helse: $svar"
ok "/api/v1/helse: $svar"

kode=$(curl -s -o /dev/null -w '%{http_code}' "$API/api/v1/meg")
[[ "$kode" == "401" ]] || feil "/api/v1/meg uten token ga $kode, ventet 401"
ok "/api/v1/meg uten token gir 401"

kode=$(curl -s -o /dev/null -w '%{http_code}' -H "Authorization: Bearer ikke.et.token" "$API/api/v1/meg")
[[ "$kode" == "401" ]] || feil "/api/v1/meg med ugyldig token ga $kode, ventet 401"
ok "/api/v1/meg med ugyldig token gir 401"

passord=$(env_verdi TEST_SAKSBEHANDLER_PASSORD)
[[ -n "$passord" ]] || feil "TEST_SAKSBEHANDLER_PASSORD mangler i $(basename "$ENV_FIL")"
tokensvar=$(curl -s -X POST "$KEYCLOAK/realms/datasheet/protocol/openid-connect/token" \
    --data-urlencode grant_type=password \
    --data-urlencode client_id=datasheet-roykttest \
    --data-urlencode username=saksbehandler \
    --data-urlencode "password=$passord" \
    --data-urlencode scope=openid)
token=$(printf '%s' "$tokensvar" | sed -n 's/.*"access_token":"\([^"]*\)".*/\1/p')
[[ -n "$token" ]] || feil "fikk ikke token fra Keycloak: $tokensvar"
ok "hentet token for saksbehandler fra Keycloak"

meg=$(curl -sf -H "Authorization: Bearer $token" "$API/api/v1/meg") || feil "/api/v1/meg avviste tokenet"
[[ "$meg" == *'"bruker":"saksbehandler"'* ]] || feil "/api/v1/meg ga feil bruker: $meg"
[[ "$meg" == *'"grupper":["saksbehandlere"]'* ]] || feil "/api/v1/meg ga ikke gruppen saksbehandlere: $meg"
ok "/api/v1/meg: $meg"

side=$(curl -sf "$ADDIN/") || feil "addin-web svarer ikke"
[[ "$side" == *"Datasheet"* ]] || feil "addin-web serverer ikke plassholdersiden"
ok "addin-web serverer plassholdersiden"

echo "Røyktesten gikk gjennom."
