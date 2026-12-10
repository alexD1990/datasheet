# Fremdrift

Oppdateres underveis i hver fase: plan før koding, hak av etter hvert steg, avvik og oppsummering til slutt. Sjekklistene og portene står i `docs/prosjektbeskrivelse.md`.

## Fase 0 – Fundament

Status: ikke startet

Første steg i fasen:
- [ ] `git init`, `.gitignore` (inkludert `.env`), og flytt `Datasheet – prosjektbeskrivelse og byggeplan.md` til `docs/prosjektbeskrivelse.md` med `git mv` etter første commit
- [ ] Bygg-pipeline i GitHub Actions som kjører tester og lager versjonerte containerbilder (signering og SBOM kan komme i fase 4, men strukturen legges nå)

Plan:

Avvik:

Oppsummering:

## Fase 1 – Spørringsmotor

Status: ikke startet

Merk: koblingene `postgres` og `databricks` (B4), ruter under `/api/v1/` og migreringer som virker med to versjoner samtidig (B6).

## Fase 2 – Excel-tillegg

Status: ikke startet

## Fase 3 – Admin og styring

Status: ikke startet

## Fase 4 – Sikkerhet og leveranse

Status: ikke startet

Merk: Helm-chart, signerte bilder, SBOM, frakoblet installasjonspakke og oppgraderingstest (B5, B6).
