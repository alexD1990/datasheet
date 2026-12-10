-- Skjemaet Datasheet får lese (B1). Bare views; tabellene i public er utilgjengelige for lesebrukeren.
-- I et ekte varehus tilsvarer dette et eget skjema i Unity Catalog med godkjente views.
CREATE SCHEMA datasheet;
COMMENT ON SCHEMA datasheet IS 'Godkjente views som Datasheet kan lese. Ingen tabeller.';

CREATE VIEW datasheet.person AS
SELECT fnr, fornavn, etternavn, fodselsdato, adresse, postnr, poststed
FROM public.person;

CREATE VIEW datasheet.virksomhet AS
SELECT orgnr, navn, orgform, bransje, stiftet, opphort, adresse, postnr, poststed
FROM public.virksomhet;

-- Hvem eide hvilken konto når. Én rad per eier og periode.
CREATE VIEW datasheet.konto_eier AS
SELECT k.kontonummer,
       k.bank,
       k.kontotype,
       k.opprettet,
       CASE WHEN ke.person_id IS NOT NULL THEN 'person' ELSE 'virksomhet' END AS eiertype,
       p.fnr                                   AS eier_fnr,
       v.orgnr                                 AS eier_orgnr,
       coalesce(p.fornavn || ' ' || p.etternavn, v.navn) AS eier_navn,
       ke.gyldig_fra,
       ke.gyldig_til
FROM public.konto k
JOIN public.konto_eier ke ON ke.konto_id = k.id
LEFT JOIN public.person p ON p.id = ke.person_id
LEFT JOIN public.virksomhet v ON v.id = ke.virksomhet_id;

-- Roller personer har i virksomheter.
CREATE VIEW datasheet.rolle AS
SELECT p.fnr,
       p.fornavn || ' ' || p.etternavn AS person_navn,
       v.orgnr,
       v.navn AS virksomhet_navn,
       r.rolle,
       r.eierandel,
       r.gyldig_fra,
       r.gyldig_til
FROM public.rolle r
JOIN public.person p ON p.id = r.person_id
JOIN public.virksomhet v ON v.id = r.virksomhet_id;

-- Familierelasjoner, lagret i begge retninger.
CREATE VIEW datasheet.familie AS
SELECT p.fnr,
       q.fnr AS relatert_fnr,
       q.fornavn || ' ' || q.etternavn AS relatert_navn,
       pr.relasjon,
       pr.gyldig_fra,
       pr.gyldig_til
FROM public.person_relasjon pr
JOIN public.person p ON p.id = pr.person_id
JOIN public.person q ON q.id = pr.relatert_person_id;
