# Keycloak (bare lokalt)

Keycloak står i for Entra ID i utvikling (B3). Realmen `datasheet` i `datasheet-realm.json` importeres
automatisk når containeren starter (`--import-realm`).

| Bruker | Gruppe |
| --- | --- |
| `saksbehandler` | `saksbehandlere` |
| `analytiker` | `analytikere` |
| `dataansvarlig` | `dataansvarlige` |

Passordene er åpenbart falske testverdier og står bare i realm-filen og i `deploy/.env.example`.

Klienten `datasheet-addin` legger gruppene i kravet `groups` (uten sti, som Entra) og setter
publikum (`aud`) til `datasheet-api`. Passordinnlogging er slått på bare for røyktesten; tillegget
bruker vanlig innlogging med PKCE fra fase 2.

Utstederen er alltid `http://localhost:8080/realms/datasheet` (`KC_HOSTNAME`), også når API-et
henter nøkkelsettet internt fra `http://keycloak:8080`.
