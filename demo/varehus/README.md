# Demo-varehus

Et lite datavarehus i Postgres med **bare syntetiske data**, til utvikling, test og demo. Står i for
kundens datavarehus i docker compose.

- `generator/kontoscript/`: generatoren og `norsk.py`, kopiert uendret fra kontoscript (se `KILDE.md`).
  Fødselsnumre følger Tenor-konvensjonen (måned + 80); orgnr og kontonumre har gyldig MOD11.
- `generator/lag_data.py`: skriver datasettet som CSV når bildet bygges.
- `sql/01_skjema.sql`: tabellene (fra kontoscript). `02_data.sql`: laster CSV-filene.
- `sql/03_datasheet.sql`: views i skjemaet `datasheet`, det eneste Datasheet får lese (B1).
- `sql/04_lesebruker.sh`: lesebrukeren `datasheet_leser`, som bare har `SELECT` på `datasheet`.
  Passordet leses fra `DATASHEET_LESER_PASSORD`.

| View | Innhold |
| --- | --- |
| `datasheet.person` | fnr, navn, fødselsdato, adresse |
| `datasheet.virksomhet` | orgnr, navn, orgform, bransje, stiftet, opphørt |
| `datasheet.konto_eier` | kontonummer, bank, kontotype og eier (fnr eller orgnr) per periode |
| `datasheet.rolle` | roller personer har i virksomheter |
| `datasheet.familie` | familierelasjoner mellom personer |

Bygg og start: `docker compose -f deploy/docker-compose.yml up -d varehus`.
