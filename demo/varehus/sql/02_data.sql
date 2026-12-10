-- Syntetiske data fra kontoscript-generatoren, skrevet som CSV når bildet bygges.
-- Tom streng uten anførselstegn betyr NULL.
COPY person (id, fnr, fornavn, etternavn, fodselsdato, adresse, postnr, poststed)
    FROM '/varehus-data/person.csv' WITH (FORMAT csv, HEADER true);
COPY virksomhet (id, orgnr, navn, orgform, bransje, stiftet, opphort, adresse, postnr, poststed)
    FROM '/varehus-data/virksomhet.csv' WITH (FORMAT csv, HEADER true);
COPY konto (id, kontonummer, bank, kontotype, opprettet)
    FROM '/varehus-data/konto.csv' WITH (FORMAT csv, HEADER true);
COPY konto_eier (id, konto_id, person_id, virksomhet_id, gyldig_fra, gyldig_til)
    FROM '/varehus-data/konto_eier.csv' WITH (FORMAT csv, HEADER true);
COPY rolle (id, person_id, virksomhet_id, rolle, eierandel, gyldig_fra, gyldig_til)
    FROM '/varehus-data/rolle.csv' WITH (FORMAT csv, HEADER true);
COPY person_relasjon (id, person_id, relatert_person_id, relasjon, gyldig_fra, gyldig_til)
    FROM '/varehus-data/person_relasjon.csv' WITH (FORMAT csv, HEADER true);

SELECT setval(pg_get_serial_sequence('person', 'id'), (SELECT max(id) FROM person));
SELECT setval(pg_get_serial_sequence('virksomhet', 'id'), (SELECT max(id) FROM virksomhet));
SELECT setval(pg_get_serial_sequence('konto', 'id'), (SELECT max(id) FROM konto));
SELECT setval(pg_get_serial_sequence('konto_eier', 'id'), (SELECT max(id) FROM konto_eier));
SELECT setval(pg_get_serial_sequence('rolle', 'id'), (SELECT max(id) FROM rolle));
SELECT setval(pg_get_serial_sequence('person_relasjon', 'id'), (SELECT max(id) FROM person_relasjon));
