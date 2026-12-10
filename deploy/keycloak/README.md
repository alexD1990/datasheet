# Keycloak (bare lokalt)

Keycloak står i for Entra ID i utvikling (B3). Realmen `datasheet` i `datasheet-realm.json` importeres
automatisk når containeren starter (`--import-realm`).

| Bruker | Gruppe |
| --- | --- |
| `saksbehandler` | `saksbehandlere` |
| `analytiker` | `analytikere` |
| `dataansvarlig` | `dataansvarlige` |

Passordene er åpenbart falske testverdier og står bare i realm-filen og i `deploy/.env.example`.

Begge klientene legger gruppene i kravet `groups` (uten sti, som Entra) og setter publikum
(`aud`) til `datasheet-api`.

| Klient | Innlogging | Brukes av |
| --- | --- | --- |
| `datasheet-addin` | vanlig innlogging med PKCE, ingen passordinnlogging | Excel-tillegget og admin-web (fase 2–3) |
| `datasheet-roykttest` | bare passordinnlogging (direct access grants) | røyktesten og lokale tester. Skal aldri finnes i et ekte miljø |

Utstederen er alltid `http://localhost:8080/realms/datasheet` (`KC_HOSTNAME`), også når API-et
henter nøkkelsettet internt fra `http://keycloak:8080`.
