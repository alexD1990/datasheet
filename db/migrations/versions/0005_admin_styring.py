"""Admin og styring (fase 3): godkjenningshendelser, styringslogg, avvik, testkjøringer og rettigheter.

Revisjon: 0005
Forrige: 0004
Laget: 2026-12-10

Bare utvidelse, så forrige API-versjon kan kjøre samtidig: nye kolonner har standardverdier, og
ingen eksisterende kolonne eller regel endres.

- `tilgang.visningsnavn`: navnet dataansvarlig skriver inn for gruppen. API-et slår aldri opp
  gruppenavn i Entra (Microsoft Graph), fordi det ville vært en forbindelse ut av sikker sone.
- `kjoring.test`: testkjøringer av utkast fra admin-web. Er med i hash-utvalget fra versjon 3.
- `godkjenning`: hendelsene i godkjenningsflyten (sendt, trukket tilbake, godkjent, avvist med
  begrunnelse, trukket). Bare tillegg. Versjonen selv kan ikke ha begrunnelsen, fordi en
  statusovergang bare kan endre status og godkjenning (B9).
- `styringslogg`: hvem som har søkt i, eksportert og verifisert revisjonsloggen. Bare tillegg,
  med egen hash-kjede (samme mønster som `kjoring`).
- `avvik`: bruker, beskrivelse og kommentar ved behandling. Et avvik kan ikke slettes, og bare
  behandlingsfeltene kan settes, én gang.
- `overvaket_nokkel`: nøkler kunden vil ha avvik på (f.eks. egne ansatte). Lagres som HMAC av den
  normaliserte nøkkelen med loggnøkkelen, ikke i klartekst.

`datasheet_api` får de rettighetene admin-web trenger. Triggerne (B9) gjelder fortsatt: API-et
kan lage og endre utkast, men ikke endre en låst versjon, og har fortsatt bare SELECT og INSERT
på `kjoring`.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

HENDELSER = "('sendt', 'trukket_tilbake', 'godkjent', 'avvist', 'trukket')"
HANDLINGER = (
    "('logg_sok', 'logg_eksport', 'logg_verifisering', 'statistikk', 'avvik_sok', 'avvik_behandlet', "
    "'styringslogg_sok', 'overvaket_endret')"
)
NOKKELTYPER = "('fnr', 'orgnr', 'kontonr')"

SEKVENSER = (
    "sporring_id_seq",
    "sporring_versjon_id_seq",
    "parameter_id_seq",
    "tilgang_id_seq",
    "godkjenning_id_seq",
    "styringslogg_id_seq",
    "avvik_id_seq",
    "overvaket_nokkel_id_seq",
)


def _bare_tillegg(tabell: str) -> None:
    op.execute(
        f"CREATE TRIGGER {tabell}_ingen_endring BEFORE UPDATE OR DELETE ON {tabell} "
        "FOR EACH ROW EXECUTE FUNCTION bare_tillegg()"
    )
    op.execute(
        f"CREATE TRIGGER {tabell}_ingen_tomming BEFORE TRUNCATE ON {tabell} "
        "FOR EACH STATEMENT EXECUTE FUNCTION bare_tillegg()"
    )


def upgrade() -> None:
    op.add_column("tilgang", sa.Column("visningsnavn", sa.Text, nullable=False, server_default=""))
    op.create_check_constraint("visningsnavn_lengde", "tilgang", "length(visningsnavn) <= 200")
    op.add_column("kjoring", sa.Column("test", sa.Boolean, nullable=False, server_default=sa.false()))

    op.execute(
        """
        CREATE FUNCTION bare_tillegg() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION '% er bare tillegg: % er ikke tillatt', TG_TABLE_NAME, TG_OP
                USING ERRCODE = 'insufficient_privilege';
        END;
        $$
        """
    )

    op.create_table(
        "godkjenning",
        sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column("versjon_id", sa.Integer, sa.ForeignKey("sporring_versjon.id"), nullable=False),
        sa.Column("hendelse", sa.Text, nullable=False),
        sa.Column("bruker_id", sa.Text, nullable=False),
        sa.Column("bruker", sa.Text, nullable=False),
        sa.Column("begrunnelse", sa.Text, nullable=True),
        # Grupper analytikeren foreslår ved innsending: [{"ad_gruppe": ..., "visningsnavn": ...}].
        sa.Column(
            "foreslatte_grupper", postgresql.JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")
        ),
        sa.Column("tid", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(f"hendelse IN {HENDELSER}", name="gyldig_hendelse"),
        sa.CheckConstraint(
            "hendelse NOT IN ('avvist', 'trukket') OR length(trim(coalesce(begrunnelse, ''))) > 0",
            name="avvisning_har_begrunnelse",
        ),
        sa.CheckConstraint("length(coalesce(begrunnelse, '')) <= 2000", name="begrunnelse_lengde"),
    )
    op.create_index("godkjenning_versjon", "godkjenning", ["versjon_id", "id"])
    _bare_tillegg("godkjenning")

    op.create_table(
        "styringslogg",
        sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column("tid", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("bruker_id", sa.Text, nullable=False),
        sa.Column("bruker", sa.Text, nullable=False),
        sa.Column("handling", sa.Text, nullable=False),
        # Filteret som ble brukt, eller ID-en til det som ble behandlet. Aldri resultatdata.
        sa.Column("detaljer", postgresql.JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("antall_rader", sa.Integer, nullable=True),
        sa.Column("hash_versjon", sa.SmallInteger, nullable=False),
        sa.Column("forrige_hash", sa.CHAR(64), nullable=False, unique=True),
        sa.Column("hash", sa.CHAR(64), nullable=False, unique=True),
        sa.CheckConstraint(f"handling IN {HANDLINGER}", name="gyldig_handling"),
        sa.CheckConstraint("forrige_hash ~ '^[0-9a-f]{64}$' AND hash ~ '^[0-9a-f]{64}$'", name="gyldig_hash"),
    )
    op.create_index("styringslogg_tid", "styringslogg", ["tid"])
    _bare_tillegg("styringslogg")

    op.add_column("avvik", sa.Column("bruker_id", sa.Text, nullable=True))
    op.add_column("avvik", sa.Column("beskrivelse", sa.Text, nullable=False, server_default=""))
    op.add_column("avvik", sa.Column("behandlet_kommentar", sa.Text, nullable=True))
    op.create_unique_constraint("avvik_en_per_regel", "avvik", ["kjoring_id", "regel"])
    op.create_index("avvik_ubehandlet", "avvik", ["opprettet"], postgresql_where=sa.text("behandlet IS NULL"))
    op.execute(
        """
        CREATE FUNCTION avvik_behandling() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'DELETE' THEN
                RAISE EXCEPTION 'avvik kan ikke slettes' USING ERRCODE = 'insufficient_privilege';
            END IF;
            IF OLD.behandlet IS NOT NULL THEN
                RAISE EXCEPTION 'avvik % er allerede behandlet', OLD.id USING ERRCODE = 'insufficient_privilege';
            END IF;
            IF (to_jsonb(NEW) - ARRAY['behandlet_av', 'behandlet', 'behandlet_kommentar'])
               <> (to_jsonb(OLD) - ARRAY['behandlet_av', 'behandlet', 'behandlet_kommentar'])
               OR NEW.behandlet_av IS NULL OR NEW.behandlet IS NULL THEN
                RAISE EXCEPTION 'bare behandlingen av avvik % kan settes', OLD.id
                    USING ERRCODE = 'insufficient_privilege';
            END IF;
            RETURN NEW;
        END;
        $$
        """
    )
    op.execute(
        "CREATE TRIGGER avvik_bare_behandling BEFORE UPDATE OR DELETE ON avvik "
        "FOR EACH ROW EXECUTE FUNCTION avvik_behandling()"
    )
    op.execute(
        "CREATE TRIGGER avvik_ingen_tomming BEFORE TRUNCATE ON avvik "
        "FOR EACH STATEMENT EXECUTE FUNCTION bare_tillegg()"
    )

    op.create_table(
        "overvaket_nokkel",
        sa.Column("id", sa.Integer, sa.Identity(), primary_key=True),
        sa.Column("nokkeltype", sa.Text, nullable=False),
        # HMAC-SHA256 (heksadesimal) av den normaliserte nøkkelen med loggnøkkelen.
        sa.Column("nokkel_hash", sa.CHAR(64), nullable=False),
        sa.Column("liste", sa.Text, nullable=False),
        sa.Column("opprettet_av", sa.Text, nullable=False),
        sa.Column("opprettet", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("nokkeltype", "nokkel_hash"),
        sa.CheckConstraint(f"nokkeltype IN {NOKKELTYPER}", name="gyldig_nokkeltype"),
        sa.CheckConstraint("nokkel_hash ~ '^[0-9a-f]{64}$'", name="gyldig_hash"),
    )

    # --- rettigheter for API-et (B9: triggerne gjelder fortsatt) ---
    op.execute("GRANT INSERT, UPDATE (beskrivelse, domene) ON sporring TO datasheet_api")
    op.execute("GRANT INSERT, UPDATE, DELETE ON sporring_versjon TO datasheet_api")
    op.execute("GRANT INSERT, DELETE ON parameter TO datasheet_api")
    op.execute(
        "GRANT INSERT, UPDATE (visningsnavn, krever_formaal, maks_rader), DELETE ON tilgang TO datasheet_api"
    )
    op.execute("GRANT SELECT, INSERT ON godkjenning, styringslogg TO datasheet_api")
    op.execute(
        "GRANT SELECT, INSERT, UPDATE (behandlet_av, behandlet, behandlet_kommentar) ON avvik TO datasheet_api"
    )
    op.execute("GRANT SELECT, INSERT, DELETE ON overvaket_nokkel TO datasheet_api")
    op.execute(f"GRANT USAGE ON SEQUENCE {', '.join(SEKVENSER)} TO datasheet_api")


def downgrade() -> None:
    op.execute(f"REVOKE ALL ON SEQUENCE {', '.join(SEKVENSER)} FROM datasheet_api")
    op.execute("REVOKE ALL ON overvaket_nokkel, godkjenning, styringslogg, avvik FROM datasheet_api")
    op.execute(
        "REVOKE INSERT, UPDATE, DELETE ON sporring, sporring_versjon, parameter, tilgang FROM datasheet_api"
    )
    op.drop_table("overvaket_nokkel")
    op.execute("DROP TRIGGER avvik_ingen_tomming ON avvik")
    op.execute("DROP TRIGGER avvik_bare_behandling ON avvik")
    op.execute("DROP FUNCTION avvik_behandling()")
    op.drop_index("avvik_ubehandlet", table_name="avvik")
    op.drop_constraint("avvik_en_per_regel", "avvik")
    op.drop_column("avvik", "behandlet_kommentar")
    op.drop_column("avvik", "beskrivelse")
    op.drop_column("avvik", "bruker_id")
    op.drop_table("styringslogg")
    op.drop_table("godkjenning")
    op.execute("DROP FUNCTION bare_tillegg()")
    op.drop_column("kjoring", "test")
    op.drop_constraint("visningsnavn_lengde", "tilgang")
    op.drop_column("tilgang", "visningsnavn")
