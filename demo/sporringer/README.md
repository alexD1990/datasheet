# Demospørringer

`lag_demosporringer.py` lager fem publiserte spørringer mot demo-varehuset, slik at Excel-tillegget
og røyktesten har noe å kjøre. **Bare for utvikling og demo.** Spørringene er ikke en migrering:
i drift lager analytikere og dataansvarlige spørringene selv (fase 3).

| Spørring | Type | Dataklasse | Formål |
| --- | --- | --- | --- |
| Person fra fødselsnummer | berikelse, `fnr` | personopplysninger | kreves |
| Kontoer for organisasjonsnummer | berikelse, `orgnr` (flere rader per nøkkel) | intern | kreves |
| Virksomheter stiftet i en periode | parameterskjema (`fra`, `til`, valgfri `orgform`) | intern | kreves ikke |
| Personer på et poststed | parameterskjema (`poststed`, valgfri `fodt_etter`); gir fødselsnumre | personopplysninger | kreves |
| Virksomhet fra organisasjonsnummer | berikelse, `orgnr` (én rad per nøkkel: navn, orgform, bransje, poststed) | intern | kreves ikke |

De to siste gjør at tillegget kan prøves uten terminalen: hent «Personer på et poststed» og berik
fødselsnummerkolonnen, eller hent «Virksomheter stiftet i en periode» og berik orgnr-kolonnen med
«Virksomhet fra organisasjonsnummer» (uten «N treff»).

Fra fase 3 lager skriptet også noe å vise i admin-web:

| Hva | Status |
| --- | --- |
| Stiftelse og nedleggelse for organisasjonsnummer (berikelse, `orgnr`) | utkast |
| Personer etter postnummer (parameterskjema) | til godkjenning, med `saksbehandlere` som foreslått gruppe |
| Listen «Ansatte (demo)» med det 11. fødselsnummeret i varehuset (`ORDER BY fnr OFFSET 10`) | overvåkede nøkler |
| Et oppslag på den ansatte og to avviste forsøk som `saksbehandler` | avvik: `overvaket_nokkel` og `mange_avviste` |

Demokjøringene går gjennom kjøremotoren med loggnøkkelen, så de står i revisjonsloggen som ekte
kjøringer. De lages bare når det ikke finnes avvik fra før. Kjøres demoen utenfor arbeidstiden
(07–17, mandag–fredag), kommer også avviket `utenfor_arbeidstid`.

`analytiker` lager og sender til godkjenning, `dataansvarlig` godkjenner, og `saksbehandlere` får
tilgang. Brukerne har faste ID-er i Keycloak-realmen, så `opprettet_av` og `godkjent_av` er de samme
hver gang. Skriptet kan kjøres flere ganger.

Compose kjører det som tjenesten `demosporringer` etter migreringene, med API-bildet og
eier-adressen til metadatabasen.
