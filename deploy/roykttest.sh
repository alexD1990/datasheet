#!/usr/bin/env bash
# Røyktest (port 0 og port 1): starter docker compose, venter på helsesjekkene og prøver API-et
# med testbrukerne fra Keycloak: /meg, katalogen, en kjøring med parameterskjema, en berikelse
# med en ugyldig nøkkel, at analytiker nektes, at revisjonsloggen verifiseres som hel (HMAC, B15),
# at API-et ikke starter uten nøkkelen til hash-kjeden, og at addin-web serverer tillegget,
# manifestet og oppsettet fra miljøet (fase 2).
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

# Leser JSON fra stdin og skriver uttrykket (Python, med svaret som `s`).
json_hent() { python3 -c "import json,sys; s=json.load(sys.stdin); print($1)"; }

# Henter et tilgangstoken fra Keycloak for en testbruker.
hent_token() {
    local bruker=$1 passord svar
    passord=$(env_verdi "$2")
    [[ -n "$passord" ]] || feil "$2 mangler i $(basename "$ENV_FIL")"
    svar=$(curl -s -X POST "$KEYCLOAK/realms/datasheet/protocol/openid-connect/token" \
        --data-urlencode grant_type=password \
        --data-urlencode client_id=datasheet-roykttest \
        --data-urlencode "username=$bruker" \
        --data-urlencode "password=$passord" \
        --data-urlencode scope=openid)
    printf '%s' "$svar" | json_hent 's["access_token"]' 2>/dev/null || feil "fikk ikke token for $bruker: $svar"
}

# POST med JSON og token. Legger svaret i $SVAR og statuskoden i $KODE.
post() {
    local r
    r=$(curl -s -w '\n%{http_code}' -X POST -H "Authorization: Bearer $1" -H 'Content-Type: application/json' \
        --data "$3" "$API$2")
    KODE=${r##*$'\n'}
    SVAR=${r%$'\n'*}
}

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
[[ "$(dc ps -a --format '{{.State}} {{.ExitCode}}' demosporringer)" == "exited 0" ]] || feil "demospørringene ble ikke laget"
ok "demospørringene er laget"

svar=$(curl -sf "$API/api/v1/helse") || feil "/api/v1/helse svarer ikke"
[[ "$svar" == *'"status":"ok"'* ]] || feil "/api/v1/helse: $svar"
ok "/api/v1/helse: $svar"

kode=$(curl -s -o /dev/null -w '%{http_code}' "$API/api/v1/meg")
[[ "$kode" == "401" ]] || feil "/api/v1/meg uten token ga $kode, ventet 401"
ok "/api/v1/meg uten token gir 401"

kode=$(curl -s -o /dev/null -w '%{http_code}' -H "Authorization: Bearer ikke.et.token" "$API/api/v1/meg")
[[ "$kode" == "401" ]] || feil "/api/v1/meg med ugyldig token ga $kode, ventet 401"
ok "/api/v1/meg med ugyldig token gir 401"

token=$(hent_token saksbehandler TEST_SAKSBEHANDLER_PASSORD)
ok "hentet token for saksbehandler fra Keycloak"

meg=$(curl -sf -H "Authorization: Bearer $token" "$API/api/v1/meg") || feil "/api/v1/meg avviste tokenet"
[[ "$meg" == *'"bruker":"saksbehandler"'* ]] || feil "/api/v1/meg ga feil bruker: $meg"
[[ "$meg" == *'"grupper":["saksbehandlere"]'* ]] || feil "/api/v1/meg ga ikke gruppen saksbehandlere: $meg"
ok "/api/v1/meg: $meg"

# --- port 1: katalog, kjøring, berikelse, tilgang og logg ---

katalog=$(curl -sf -H "Authorization: Bearer $token" "$API/api/v1/katalog") || feil "/api/v1/katalog svarer ikke"
antall=$(printf '%s' "$katalog" | json_hent 'len(s)')
[[ "$antall" == "5" ]] || feil "katalogen for saksbehandler har $antall spørringer, ventet 5: $katalog"
ok "katalogen viser saksbehandler 5 spørringer"
id_for() { printf '%s' "$katalog" | json_hent "next(o['id'] for o in s if o['navn'] == '$1')"; }
id_person=$(id_for "Person fra fødselsnummer")
id_virksomhet=$(id_for "Virksomheter stiftet i en periode")

fnr=$(curl -sf -H "Authorization: Bearer $token" "$API/api/v1/katalog?nokkeltype=fnr" | json_hent '[o["navn"] for o in s]')
[[ "$fnr" == "['Person fra fødselsnummer']" ]] || feil "katalogen filtrert på fnr: $fnr"
ok "katalogen filtrert på fnr gir bare personberikelsen"
orgnr=$(curl -sf -H "Authorization: Bearer $token" "$API/api/v1/katalog?nokkeltype=orgnr" | json_hent 'sorted(o["navn"] for o in s)')
[[ "$orgnr" == "['Kontoer for organisasjonsnummer', 'Virksomhet fra organisasjonsnummer']" ]] || feil "katalogen filtrert på orgnr: $orgnr"
ok "katalogen filtrert på orgnr gir kontoer og virksomhet"

post "$token" "/api/v1/kjor/$id_virksomhet" '{"parametre": {"fra": "2000-01-01", "til": "2025-12-31", "orgform": "AS"}}'
svar=$SVAR
[[ "$KODE" == "200" ]] || feil "kjøring ga $KODE: $svar"
rader=$(printf '%s' "$svar" | json_hent 's["antall_rader"] if all(r[2] == "AS" for r in s["rader"]) else -1')
((rader > 0)) || feil "kjøringen ga ingen rader eller feil orgform: $svar"
ok "kjøring med parameterskjema: $rader virksomheter (AS)"

mapfile -t personer < <(dc exec -T varehus psql -U varehus -d varehus -tAc "SELECT fnr FROM datasheet.person ORDER BY fnr LIMIT 2")
((${#personer[@]} == 2)) || feil "fant ikke fødselsnumre i demo-varehuset"
nokler="[\"${personer[0]}\", \"${personer[1]:0:6} ${personer[1]:6}\", \"12345678901\"]"
post "$token" "/api/v1/berik/$id_person" "{\"nokler\": $nokler}"
svar=$SVAR
[[ "$KODE" == "400" && "$svar" == *"Formål"* ]] || feil "berikelse uten formål ga $KODE: $svar"
ok "berikelse uten formål avvises (400)"
post "$token" "/api/v1/berik/$id_person" "{\"nokler\": $nokler, \"formaal\": \"Røyktest 1\"}"
svar=$SVAR
[[ "$KODE" == "200" ]] || feil "berikelse ga $KODE: $svar"
resultat=$(printf '%s' "$svar" | json_hent '(len(s["rader"]), [u["verdi"] for u in s["ugyldige_nokler"]], s["kolonner"][0])')
[[ "$resultat" == "(2, ['12345678901'], 'nokkel')" ]] || feil "berikelsen ga uventet svar: $svar"
ok "berikelse: 2 personer, 1 ugyldig nøkkel med grunn"

analytiker=$(hent_token analytiker TEST_ANALYTIKER_PASSORD)
post "$analytiker" "/api/v1/kjor/$id_virksomhet" '{"parametre": {"fra": "2000-01-01", "til": "2025-12-31"}}'
svar=$SVAR
[[ "$KODE" == "403" ]] || feil "analytiker fikk $KODE, ventet 403: $svar"
ok "analytiker nektes kjøring (403)"
kode=$(curl -s -o /dev/null -w '%{http_code}' -H "Authorization: Bearer $token" "$API/api/v1/styring/logg/verifiser")
[[ "$kode" == "403" ]] || feil "saksbehandler fikk $kode på styringsflaten, ventet 403"
ok "saksbehandler nektes styringsflaten (403)"

dataansvarlig=$(hent_token dataansvarlig TEST_DATAANSVARLIG_PASSORD)
svar=$(curl -sf -H "Authorization: Bearer $dataansvarlig" "$API/api/v1/styring/logg/verifiser") || feil "verifisering feilet"
[[ "$(printf '%s' "$svar" | json_hent 's["ok"] and s["antall"] >= 4')" == "True" ]] || feil "loggen er ikke hel: $svar"
ok "revisjonsloggen er hel: $(printf '%s' "$svar" | json_hent 'str(s["antall"]) + " rader, siste hash " + s["siste_hash"][:12]')"

# B15: uten nøkkelen til hash-kjeden starter ikke API-et (samme bilde, nøkkelen tom).
if utdata=$(dc run --rm --no-deps -T -e DATASHEET_LOGG_HMAC_NOKKEL= api \
    python -c "from app.main import lag_app; lag_app()" 2>&1); then
    feil "API-et startet uten DATASHEET_LOGG_HMAC_NOKKEL"
fi
[[ "$utdata" == *logg_hmac_nokkel* ]] || feil "API-et stoppet uten nøkkelen, men ikke med en tydelig melding: $utdata"
[[ "$utdata" != *"$(env_verdi DATASHEET_API_DB_PASSORD)"* ]] || feil "feilmeldingen viser databasepassordet"
ok "API-et starter ikke uten nøkkelen til hash-kjeden"

# addin-web: oppgaveruten, innloggingssiden, manifestet og oppsettet fra miljøet, med CSP.
side=$(curl -sf "$ADDIN/taskpane.html") || feil "addin-web serverer ikke oppgaveruten"
[[ "$side" == *"<title>Datasheet</title>"* && "$side" == *"./assets/taskpane-"* ]] \
    || feil "oppgaveruten mangler tittel eller den bygde koden"
curl -sf -o /dev/null "$ADDIN/palogging.html" || feil "addin-web serverer ikke innloggingssiden"
js=$(sed -n 's#.*src="\./\(assets/taskpane-[^"]*\.js\)".*#\1#p' <<<"$side")
curl -sf -o /dev/null "$ADDIN/$js" || feil "addin-web serverer ikke $js"
ok "addin-web serverer oppgaveruten og innloggingssiden"

manifest=$(curl -sf "$ADDIN/manifest.xml") || feil "addin-web serverer ikke manifest.xml"
[[ "$manifest" == *"<SourceLocation DefaultValue=\"$ADDIN/taskpane.html\"/>"* ]] \
    || feil "manifestet peker ikke på $ADDIN/taskpane.html"
[[ "$manifest" == *'<OfficeMenu id="ContextMenuCell">'* && "$manifest" != *'${'* ]] \
    || feil "manifestet mangler høyreklikkmenyen eller har plassholdere igjen"
ok "addin-web serverer manifestet for $ADDIN med høyreklikkmeny"

curl -sf "$ADDIN/oppsett.json" | json_hent 's["api"] == "'"$API"'" and s["palogging"] == "keycloak"' \
    | grep -qx True || feil "oppsett.json peker ikke på API-et og Keycloak"
csp=$(curl -sfI "$ADDIN/taskpane.html" | tr -d '\r' | sed -n 's/^[Cc]ontent-[Ss]ecurity-[Pp]olicy: //p')
[[ "$csp" == *"connect-src 'self' $API $KEYCLOAK;"* && "$csp" == *"script-src 'self' https://appsforoffice.microsoft.com;"* ]] \
    || feil "CSP-en åpner for mer eller annet enn API-et, Keycloak og office.js: $csp"
[[ "$(curl -s -o /dev/null -w '%{http_code}' "$ADDIN/nettleser.html")" == 404 ]] \
    || feil "nettleservarianten er med i addin-web-bildet"
ok "oppsett.json og CSP-en kommer fra miljøet; nettleservarianten er ikke med"

# Fase 3: admin og styring. Roller, demodata og admin-web servert av API-et (B5).
for sti in admin/sporringer styring/logg styring/avvik; do
    kode=$(curl -s -o /dev/null -w '%{http_code}' -H "Authorization: Bearer $token" "$API/api/v1/$sti")
    [[ "$kode" == "403" ]] || feil "saksbehandler fikk $kode på /api/v1/$sti, ventet 403"
done
ok "saksbehandler nektes admin og styring (403)"
svar=$(curl -sf -H "Authorization: Bearer $dataansvarlig" "$API/api/v1/admin/sporringer") || feil "admin-listen feilet"
[[ "$(printf '%s' "$svar" | json_hent 'sum(1 for x in s if x["utkast"]) >= 1 and sum(1 for x in s if x["til_godkjenning"]) >= 1')" == "True" ]] \
    || feil "demodataene mangler utkast eller versjon til godkjenning: $svar"
svar=$(curl -sf -H "Authorization: Bearer $dataansvarlig" "$API/api/v1/styring/avvik") || feil "avvikslisten feilet"
[[ "$(printf '%s' "$svar" | json_hent 'any(a["regel"] == "overvaket_nokkel" for a in s)')" == "True" ]] \
    || feil "demodataene mangler avvik for overvåket nøkkel: $svar"
ok "demodata: utkast, versjon til godkjenning og avvik"
svar=$(curl -sf -H "Authorization: Bearer $dataansvarlig" "$API/api/v1/styring/styringslogg?grense=5") || feil "styringsloggen feilet"
[[ "$(printf '%s' "$svar" | json_hent '[x["handling"] for x in s[:2]] == ["avvik_sok", "logg_verifisering"]')" == "True" ]] \
    || feil "styringssøkene er ikke logget: $svar"
ok "styringssøkene er logget i styringsloggen"

side=$(curl -sf "$API/admin/") || feil "API-et serverer ikke admin-web"
[[ "$side" == *"<title>Datasheet – admin og styring</title>"* && "$side" == *"./assets/index-"* ]] \
    || feil "admin-web mangler tittel eller den bygde koden"
curl -sf -o /dev/null "$API/admin/palogging.html" || feil "API-et serverer ikke innloggingssiden til admin-web"
curl -sf "$API/admin/oppsett.json" | json_hent 's["api"] == "'"$API"'" and s["keycloak"]["klientId"] == "datasheet-admin"' \
    | grep -qx True || feil "admin-web sitt oppsett.json peker ikke på API-et og klienten datasheet-admin"
csp=$(curl -sfI "$API/admin/" | tr -d '\r' | sed -n 's/^[Cc]ontent-[Ss]ecurity-[Pp]olicy: //p')
[[ "$csp" == *"script-src 'self';"* && "$csp" == *"connect-src 'self' $KEYCLOAK;"* && "$csp" == *"frame-ancestors 'none'"* ]] \
    || feil "CSP-en for admin-web åpner for mer enn API-et og Keycloak: $csp"
ok "API-et serverer admin-web under /admin/ med oppsett og streng CSP"

echo "Røyktesten gikk gjennom."
