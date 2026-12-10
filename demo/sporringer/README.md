# Demospørringer

`lag_demosporringer.py` lager tre publiserte spørringer mot demo-varehuset, slik at Excel-tillegget
og røyktesten har noe å kjøre. **Bare for utvikling og demo.** Spørringene er ikke en migrering:
i drift lager analytikere og dataansvarlige spørringene selv (fase 3).

| Spørring | Type | Dataklasse | Formål |
| --- | --- | --- | --- |
| Person fra fødselsnummer | berikelse, `fnr` | personopplysninger | kreves |
| Kontoer for organisasjonsnummer | berikelse, `orgnr` | intern | kreves |
| Virksomheter stiftet i en periode | parameterskjema (`fra`, `til`, valgfri `orgform`) | intern | kreves ikke |

`analytiker` lager og sender til godkjenning, `dataansvarlig` godkjenner, og `saksbehandlere` får
tilgang. Brukerne har faste ID-er i Keycloak-realmen, så `opprettet_av` og `godkjent_av` er de samme
hver gang. Skriptet kan kjøres flere ganger.

Compose kjører det som tjenesten `demosporringer` etter migreringene, med API-bildet og
eier-adressen til metadatabasen.
