# Gratis offentlig demo med Render + Neon (0 kr)

Denne oppskriften setter opp Datasheet-demoen på en offentlig HTTPS-adresse uten kostnad og uten kredittkort.

> Merk: Render Free går i dvale etter 15 minutter uten trafikk. Første forespørsel etter en pause tar ca. 30–50 sekunder.

## Steg 1: Opprett to databaser i Neon (gratis)

1. Gå til [neon.tech](https://neon.tech) og logg inn (f.eks. med GitHub).
2. Opprett et nytt prosjekt (f.eks. `datasheet-demo`, region **Europe / Frankfurt**).
3. Opprett to databaser i prosjektet (under **Databases**):
   - `metadata`
   - `varehus`
4. Kopier tilkoblingsstrengen rett ut av Neon for hver av dem (`postgresql://...` konverteres automatisk ved oppstart):
   - `DATASHEET_METADATA_URL`: tilkoblingsstrengen til `metadata`
   - `DATASHEET_VAREHUS_URL`: tilkoblingsstrengen til `varehus`

## Steg 2: Deploy på Render fra GitHub (gratis)

1. Push branchen til GitHub (eller merge til `main`).
2. Gå til [render.com](https://render.com) og logg inn med GitHub.
3. Velg **New → Blueprint** og koble til `datasheet`-repoet.
4. Render leser `render.yaml` automatisk og spør bare om de to databasestrengene:
   - `DATASHEET_METADATA_URL`
   - `DATASHEET_VAREHUS_URL`
5. Klikk **Apply**.

Ved første oppstart kjører containeren automatisk `deploy/demo_init.py`, som:
- migrerer metadatabasen (tilpasset Neon uten `CREATEROLE`),
- oppretter alle fire bransjeskjemaer og laster syntetiske data i `varehus`,
- legger inn alle demospørringer, tilganger og demo-avvik.

Når statusen er **Live**, åpner du `https://<din-app>.onrender.com/` — den sender deg rett til `/demo/`.
