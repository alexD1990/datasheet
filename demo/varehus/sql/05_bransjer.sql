-- Bransjedatabaser for Datasheet-demo (D2): fire separate skjemaer med 100 % syntetiske norske data.
-- Skjemaet `datasheet` røres ikke (brukes av eksisterende tester og standard demo).

-- ============================================================================
-- 1. OFFENTLIG (Etat / Bank & AML, inkl. nettverkssøk)
-- ============================================================================
CREATE SCHEMA offentlig;
COMMENT ON SCHEMA offentlig IS 'Offentlig etat og AML: personer, virksomheter, kontoer, roller, familie og nettverkskoblinger.';

CREATE VIEW offentlig.person AS
SELECT fnr, fornavn, etternavn, fodselsdato, adresse, postnr, poststed
FROM public.person;

CREATE VIEW offentlig.virksomhet AS
SELECT orgnr, navn, orgform, bransje, stiftet, opphort, adresse, postnr, poststed
FROM public.virksomhet;

CREATE VIEW offentlig.konto_eier AS
SELECT * FROM datasheet.konto_eier;

CREATE VIEW offentlig.rolle AS
SELECT * FROM datasheet.rolle;

CREATE VIEW offentlig.familie AS
SELECT * FROM datasheet.familie;

-- Samlet personprofil (én rad per fnr): generell info, sivilstatus og familierelasjoner (barn, foreldre, søsken, ektefelle).
CREATE VIEW offentlig.person_profil AS
SELECT p.fnr,
       p.fornavn,
       p.etternavn,
       p.fodselsdato,
       p.adresse,
       p.postnr,
       p.poststed,
       CASE
           WHEN EXISTS (
               SELECT 1 FROM public.person_relasjon pr
               WHERE pr.person_id = p.id AND pr.relasjon = 'ektefelle'
           ) THEN 'Gift'
           WHEN (p.id % 4) = 0 THEN 'Samboer'
           WHEN (p.id % 5) = 0 THEN 'Skilt'
           ELSE 'Ugift'
       END AS sivilstatus,
       coalesce(
           (
               SELECT string_agg(
                   initcap(pr.relasjon) || ': ' || q.fornavn || ' ' || q.etternavn || ' (' || q.fnr || ')',
                   '; ' ORDER BY pr.relasjon, q.fornavn
               )
               FROM public.person_relasjon pr
               JOIN public.person q ON q.id = pr.relatert_person_id
               WHERE pr.person_id = p.id
           ),
           'Ingen registrerte'
       ) AS relasjoner
FROM public.person p;

-- Nettverkskoblinger: personer koblet via felles styre/eierskap i samme virksomhet eller familie.
CREATE VIEW offentlig.nettverk_kobling AS
SELECT p1.fnr AS fnr,
       p1.fornavn || ' ' || p1.etternavn AS person_navn,
       'felles_virksomhet'::text AS koblingstype,
       v.navn || ' (' || r1.rolle || ' / ' || r2.rolle || ')' AS relasjon_detalj,
       p2.fnr AS koblet_fnr,
       p2.fornavn || ' ' || p2.etternavn AS koblet_navn,
       v.orgnr AS via_orgnr
FROM public.rolle r1
JOIN public.rolle r2 ON r1.virksomhet_id = r2.virksomhet_id AND r1.person_id <> r2.person_id
JOIN public.person p1 ON p1.id = r1.person_id
JOIN public.person p2 ON p2.id = r2.person_id
JOIN public.virksomhet v ON v.id = r1.virksomhet_id
UNION ALL
SELECT p1.fnr AS fnr,
       p1.fornavn || ' ' || p1.etternavn AS person_navn,
       'familie'::text AS koblingstype,
       pr.relasjon AS relasjon_detalj,
       p2.fnr AS koblet_fnr,
       p2.fornavn || ' ' || p2.etternavn AS koblet_navn,
       NULL::text AS via_orgnr
FROM public.person_relasjon pr
JOIN public.person p1 ON p1.id = pr.person_id
JOIN public.person p2 ON p2.id = pr.relatert_person_id;

-- ============================================================================
-- 2. BILVERKSTED (Kjøretøy, servicehistorikk og forsikringsskader)
-- ============================================================================
CREATE SCHEMA bilverksted;
COMMENT ON SCHEMA bilverksted IS 'Bilverksted og kjøretøy: kjennemerke, eierhistorikk, verkstedordre og skadesaker.';

CREATE TABLE bilverksted.kjoretoy (
    regnr text PRIMARY KEY,
    merke text NOT NULL,
    modell text NOT NULL,
    arsmodell integer NOT NULL,
    drivstoff text NOT NULL,
    eu_frist date NOT NULL,
    siste_km integer NOT NULL,
    eier_navn text NOT NULL,
    eier_fnr text,
    eier_poststed text NOT NULL
);

CREATE TABLE bilverksted.eierhistorikk (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    regnr text NOT NULL REFERENCES bilverksted.kjoretoy(regnr),
    eier_navn text NOT NULL,
    eier_type text NOT NULL,
    fra_dato date NOT NULL,
    til_dato date
);

CREATE TABLE bilverksted.verkstedordre (
    ordrenr text PRIMARY KEY,
    regnr text NOT NULL REFERENCES bilverksted.kjoretoy(regnr),
    dato date NOT NULL,
    verksted text NOT NULL,
    km_stand integer NOT NULL,
    arbeid text NOT NULL,
    belop_nok integer NOT NULL
);

CREATE TABLE bilverksted.skadesak (
    saksnr text PRIMARY KEY,
    regnr text NOT NULL REFERENCES bilverksted.kjoretoy(regnr),
    hendelsesdato date NOT NULL,
    skadetype text NOT NULL,
    alvorlighet text NOT NULL,
    status text NOT NULL,
    takst_nok integer NOT NULL
);

INSERT INTO bilverksted.kjoretoy (regnr, merke, modell, arsmodell, drivstoff, eu_frist, siste_km, eier_navn, eier_fnr, eier_poststed) VALUES
('EL90123', 'Volkswagen', 'ID.4 Pro', 2023, 'Elektrisk', '2027-05-31', 38400, 'Emma Brekke', '05875234589', 'Oslo'),
('AB12345', 'Toyota', 'RAV4 Hybrid', 2021, 'Hybrid', '2026-11-30', 74200, 'Marit Strand', '15837804806', 'Bergen'),
('EV44210', 'Tesla', 'Model Y Long Range', 2024, 'Elektrisk', '2028-03-31', 19850, 'Odd Fjeld', '26908105337', 'Trondheim'),
('DN77801', 'Volvo', 'XC60 Recharge', 2022, 'Plug-in hybrid', '2026-09-30', 52100, 'Henrik Johnsen', '21919207059', 'Stavanger'),
('SU30912', 'Skoda', 'Enyaq iV 80', 2023, 'Elektrisk', '2027-08-31', 41600, 'Morten Sørensen', '27818206637', 'Sørli'),
('KH55104', 'Ford', 'Transit Custom', 2020, 'Diesel', '2026-06-30', 118900, 'Odd Henriksen', '15868747215', 'Ålesund'),
('BT81234', 'Hyundai', 'IONIQ 5', 2022, 'Elektrisk', '2026-10-31', 61300, 'Mari Pettersen', '08879319642', 'Tromsø'),
('DR60492', 'BMW', 'iX3', 2023, 'Elektrisk', '2027-04-30', 29500, 'Åse Lund', '02908444992', 'Drammen');

INSERT INTO bilverksted.eierhistorikk (regnr, eier_navn, eier_type, fra_dato, til_dato) VALUES
('EL90123', 'Nordlys Bygg AS', 'virksomhet', '2023-05-12', NULL),
('AB12345', 'Vest Auto AS', 'virksomhet', '2021-02-01', '2022-08-14'),
('AB12345', 'Kari Solberg', 'person', '2022-08-15', NULL),
('EV44210', 'Fjord Transport AS', 'virksomhet', '2024-03-04', NULL),
('DN77801', 'Per Halvorsen', 'person', '2022-09-19', NULL),
('SU30912', 'Sørli Elektro AS', 'virksomhet', '2023-08-01', NULL),
('KH55104', 'Vestlandet VVS AS', 'virksomhet', '2020-06-11', NULL),
('BT81234', 'Marte Lind', 'person', '2022-10-05', NULL),
('DR60492', 'Grønn Logistikk AS', 'virksomhet', '2023-04-20', NULL);

INSERT INTO bilverksted.verkstedordre (ordrenr, regnr, dato, verksted, km_stand, arbeid, belop_nok) VALUES
('VO-2026-001', 'EL90123', '2026-03-14', 'Oslo Bilservice AS', 34100, 'Årsservice og bremsevæske', 6450),
('VO-2026-002', 'AB12345', '2026-04-02', 'Bergen Auto Verksted', 71500, 'EU-kontroll og nye bremseklosser', 9800),
('VO-2026-003', 'EV44210', '2026-05-19', 'Trondheim Elbil Service', 18200, 'Hjulstilling og dekkskift', 3900),
('VO-2026-004', 'DN77801', '2026-06-11', 'Stavanger Motor AS', 49800, 'Service 50 000 km + programvareoppdatering', 11200),
('VO-2026-005', 'SU30912', '2026-07-22', 'Sørli Bil og Karosseri', 39900, 'Skift av frontrute og kalibrering', 14500),
('VO-2026-006', 'KH55104', '2026-08-08', 'Ålesund Nyttekjøretøy', 116400, 'Registerreim og storservice', 18900),
('VO-2026-007', 'BT81234', '2026-09-15', 'Tromsø Bilverksted', 59100, 'Bytte av 12V-batteri og service', 5200),
('VO-2026-008', 'DR60492', '2026-10-03', 'Drammen Autoservice', 28400, 'EU-forhåndssjekk og bremserens', 4100);

INSERT INTO bilverksted.skadesak (saksnr, regnr, hendelsesdato, skadetype, alvorlighet, status, takst_nok) VALUES
('SK-2026-101', 'AB12345', '2026-01-18', 'Påkjørsel bakfra', 'middels', 'ferdig', 42000),
('SK-2026-102', 'SU30912', '2026-07-19', 'Steinsprut frontrute', 'lav', 'ferdig', 14500),
('SK-2026-103', 'KH55104', '2026-10-12', 'Sideskade ved rygging', 'middels', 'under_behandling', 36500),
('SK-2026-104', 'EL90123', '2026-11-04', 'Parkeringsskade støtfanger', 'lav', 'apen', 19800);

-- ============================================================================
-- 3. NETTBUTIKK (Netthandel, kunder, produkter, ordre og returer)
-- ============================================================================
CREATE SCHEMA nettbutikk;
COMMENT ON SCHEMA nettbutikk IS 'Netthandel og logistikk: kunder, produkter, ordre, ordrelinjer og returer.';

CREATE TABLE nettbutikk.kunde (
    kundenr text PRIMARY KEY,
    navn text NOT NULL,
    segment text NOT NULL,
    lojalitetsniva text NOT NULL,
    poststed text NOT NULL,
    registrert date NOT NULL,
    total_omsetning_nok integer NOT NULL,
    antall_ordre integer NOT NULL
);

CREATE TABLE nettbutikk.produkt (
    varenr text PRIMARY KEY,
    navn text NOT NULL,
    kategori text NOT NULL,
    pris_nok integer NOT NULL,
    lagerantall integer NOT NULL,
    leverandor text NOT NULL
);

CREATE TABLE nettbutikk.ordre (
    ordrenr text PRIMARY KEY,
    kundenr text NOT NULL REFERENCES nettbutikk.kunde(kundenr),
    dato date NOT NULL,
    total_nok integer NOT NULL,
    status text NOT NULL
);

CREATE TABLE nettbutikk.ordrelinje (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    ordrenr text NOT NULL REFERENCES nettbutikk.ordre(ordrenr),
    varenr text NOT NULL REFERENCES nettbutikk.produkt(varenr),
    antall integer NOT NULL,
    enhetspris_nok integer NOT NULL
);

CREATE TABLE nettbutikk.retur_reklamasjon (
    returnr text PRIMARY KEY,
    ordrenr text NOT NULL REFERENCES nettbutikk.ordre(ordrenr),
    varenr text NOT NULL REFERENCES nettbutikk.produkt(varenr),
    dato date NOT NULL,
    arsak text NOT NULL,
    status text NOT NULL
);

INSERT INTO nettbutikk.kunde (kundenr, navn, segment, lojalitetsniva, poststed, registrert, total_omsetning_nok, antall_ordre) VALUES
('K-100001', 'Ingrid Bakken', 'Privat', 'Gull', 'Oslo', '2023-02-14', 48900, 14),
('K-100002', 'Fjord Kontor AS', 'Bedrift', 'Platina', 'Bergen', '2022-09-01', 214500, 38),
('K-100003', 'Henrik Moen', 'Privat', 'Sølv', 'Trondheim', '2024-05-20', 16400, 6),
('K-100004', 'Nordic Design Studio AS', 'Bedrift', 'Gull', 'Stavanger', '2023-11-11', 92300, 19),
('K-100005', 'Sofie Nygård', 'Privat', 'Bronse', 'Tromsø', '2025-01-08', 6200, 2),
('K-100006', 'Sørli Barnehage', 'Offentlig', 'Gull', 'Sørli', '2023-08-22', 63100, 11);

INSERT INTO nettbutikk.produkt (varenr, navn, kategori, pris_nok, lagerantall, leverandor) VALUES
('SKU-1001', 'Ergonomisk kontorstol Pro', 'Møbler', 6490, 42, 'Nordic Seating AS'),
('SKU-1002', 'Hev/senk skrivebord 160x80', 'Møbler', 7990, 18, 'Nordic Seating AS'),
('SKU-1003', '27" 4K USB-C Skjerm', 'Elektronikk', 5490, 65, 'SkjermTek Norge'),
('SKU-1004', 'Støydempende hodetelefoner', 'Lyd', 3290, 110, 'Akustikk Import AS'),
('SKU-1005', 'Mekanisk tastatur Nordisk', 'Tilbehør', 1690, 84, 'Tast & Klikk AS'),
('SKU-1006', 'Dokkingstasjon Thunderbolt 4', 'Tilbehør', 2890, 7, 'SkjermTek Norge');

INSERT INTO nettbutikk.ordre (ordrenr, kundenr, dato, total_nok, status) VALUES
('ORD-2026-501', 'K-100001', '2026-09-10', 9780, 'levert'),
('ORD-2026-502', 'K-100002', '2026-10-02', 32450, 'levert'),
('ORD-2026-503', 'K-100003', '2026-10-18', 4980, 'levert'),
('ORD-2026-504', 'K-100004', '2026-11-05', 23970, 'sendt'),
('ORD-2026-505', 'K-100005', '2026-11-19', 3290, 'levert'),
('ORD-2026-506', 'K-100006', '2026-12-01', 19470, 'behandles');

INSERT INTO nettbutikk.ordrelinje (ordrenr, varenr, antall, enhetspris_nok) VALUES
('ORD-2026-501', 'SKU-1001', 1, 6490),
('ORD-2026-501', 'SKU-1004', 1, 3290),
('ORD-2026-502', 'SKU-1001', 5, 6490),
('ORD-2026-503', 'SKU-1004', 1, 3290),
('ORD-2026-503', 'SKU-1005', 1, 1690),
('ORD-2026-504', 'SKU-1002', 3, 7990),
('ORD-2026-505', 'SKU-1004', 1, 3290),
('ORD-2026-506', 'SKU-1001', 3, 6490);

INSERT INTO nettbutikk.retur_reklamasjon (returnr, ordrenr, varenr, dato, arsak, status) VALUES
('RET-2026-01', 'ORD-2026-503', 'SKU-1005', '2026-10-25', 'Feil layout', 'refundert'),
('RET-2026-02', 'ORD-2026-505', 'SKU-1004', '2026-11-28', 'Defekt mikrofon', 'under_behandling');

-- ============================================================================
-- 4. BANK_KREDITT (Engasjement, sikkerhet, transaksjoner og risikoscore)
-- ============================================================================
CREATE SCHEMA bank_kreditt;
COMMENT ON SCHEMA bank_kreditt IS 'Bank og kreditt: utlånsengasjement, pantesikkerhet, transaksjonsoppsummering og risikoscore.';

CREATE VIEW bank_kreditt.engasjement AS
SELECT ('ENG-' || lpad(p.id::text, 5, '0')) AS engasjement_id,
       p.fnr,
       p.fornavn || ' ' || p.etternavn AS kunde_navn,
       CASE (p.id % 3)
           WHEN 0 THEN 'Boliglån'
           WHEN 1 THEN 'Rammelån'
           ELSE 'Billån'
       END AS produkttype,
       (1500000 + (p.id % 7) * 450000) AS ramme_nok,
       (1100000 + (p.id % 7) * 320000) AS saldo_nok,
       round((4.65 + (p.id % 5) * 0.25)::numeric, 2) AS rente_pst,
       CASE WHEN (p.id % 11) = 0 THEN 'overvaket' ELSE 'normal' END AS status
FROM public.person p;

CREATE VIEW bank_kreditt.sikkerhet AS
SELECT ('SIK-' || lpad(p.id::text, 5, '0')) AS sikkerhet_id,
       p.fnr,
       CASE (p.id % 2) WHEN 0 THEN 'Boligeiendom' ELSE 'Fritidsbolig' END AS sikkerhetstype,
       p.poststed AS kommune,
       (2600000 + (p.id % 6) * 600000) AS markedsverdi_nok,
       round((55.0 + (p.id % 30))::numeric, 1) AS belaningsgrad_pst
FROM public.person p;

CREATE VIEW bank_kreditt.konto_detalj AS
SELECT DISTINCT ON (k.kontonummer)
       k.kontonummer,
       coalesce(p.fornavn || ' ' || p.etternavn, v.navn) AS eier_navn,
       p.fnr AS eier_fnr,
       coalesce(disp.fornavn || ' ' || disp.etternavn, 'Ingen disponent') AS disponent_navn,
       disp.fnr AS disponent_fnr,
       k.bank,
       k.kontotype,
       k.opprettet,
       CASE WHEN (k.id % 13) = 0 THEN 'Under kontroll' ELSE 'Aktiv' END AS status
FROM public.konto k
JOIN public.konto_eier ke ON ke.konto_id = k.id
LEFT JOIN public.person p ON p.id = ke.person_id
LEFT JOIN public.virksomhet v ON v.id = ke.virksomhet_id
LEFT JOIN LATERAL (
    SELECT q.fornavn, q.etternavn, q.fnr
    FROM public.person_relasjon pr
    JOIN public.person q ON q.id = pr.relatert_person_id
    WHERE pr.person_id = p.id
    ORDER BY CASE pr.relasjon WHEN 'ektefelle' THEN 0 ELSE 1 END, q.id
    LIMIT 1
) disp ON TRUE
ORDER BY k.kontonummer, ke.gyldig_til NULLS FIRST, ke.id DESC;

CREATE VIEW bank_kreditt.transaksjon_oppsummering AS
SELECT k.kontonummer,
       k.bank,
       k.kontotype,
       (12 + (k.id % 45)) AS antall_inn_90d,
       (18 + (k.id % 60)) AS antall_ut_90d,
       (85000 + (k.id % 9) * 42000) AS sum_inn_90d_nok,
       (72000 + (k.id % 9) * 38000) AS sum_ut_90d_nok,
       (k.id % 4) AS antall_utland_90d
FROM public.konto k;

CREATE VIEW bank_kreditt.risikoscore AS
SELECT v.orgnr,
       v.navn AS virksomhet_navn,
       v.bransje,
       (35 + (v.id % 60)) AS kredittscore,
       CASE
           WHEN (v.id % 10) = 0 THEN 'høy'
           WHEN (v.id % 3) = 0 THEN 'middels'
           ELSE 'lav'
       END AS aml_risiko,
       date '2026-11-01' - ((v.id % 90)::integer) AS sist_vurdert
FROM public.virksomhet v;

-- ============================================================================
-- Rettigheter til lesebrukeren (kun USAGE + SELECT, fortsatt read-only)
-- ============================================================================
GRANT USAGE ON SCHEMA offentlig, bilverksted, nettbutikk, bank_kreditt TO datasheet_leser;
GRANT SELECT ON ALL TABLES IN SCHEMA offentlig, bilverksted, nettbutikk, bank_kreditt TO datasheet_leser;
