"""Loggperioder, kontrollpunkter, nøkkel-ID og sikker sletting av utløpte perioder (B14, B15, B26, B27).

Revisjon: 0006
Forrige: 0005
Laget: 2026-12-26

Bare utvidelse for eksisterende tabeller (`periode_id` er nullable på `kjoring` og `styringslogg`),
slik at forrige API-versjon kan kjøre samtidig under oppgradering.

- `logg_periode`: én rad per kalendermåned (eller nødrotasjonsperiode) per kjede (`kjoring` /
  `styringslogg`). Lagrer `nokkel_id` (aldri selve nøkkelen), `start_hash`, `siste_hash` og
  `antall_rader`. Rader i `logg_periode` kan aldri slettes: kontrollpunktet beholdes etter at
  utløpte rader slettes.
- `datasheet_vedlikehold`: egen databaserolle (NOLOGIN) for vedlikeholdsjobben som sletter hele,
  avsluttede og utløpte perioder. `datasheet_api` har fortsatt aldri DELETE på `kjoring`,
  `styringslogg` eller `avvik`.
- Triggerne på `kjoring`, `styringslogg` og `avvik` avviser fortsatt alle enkeltslettinger og
  endringer. Sletting er kun tillatt for hele avsluttede perioder når `datasheet.slett_periode_id`
  er satt i transaksjonen (og for `avvik` bare når avviket er behandlet).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

KJEDER = "('kjoring', 'styringslogg')"
PERIODESTATUS = "('apen', 'avsluttet', 'slettet')"


def upgrade() -> None:
    op.create_table(
        "logg_periode",
        sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column("kjede", sa.Text, nullable=False),
        sa.Column("periode", sa.Text, nullable=False),
        sa.Column("nokkel_id", sa.Text, nullable=False),
        sa.Column("status", sa.Text, nullable=False, server_default="apen"),
        sa.Column("startet", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("avsluttet", sa.DateTime(timezone=True), nullable=True),
        sa.Column("slettet", sa.DateTime(timezone=True), nullable=True),
        sa.Column("forste_id", sa.BigInteger, nullable=True),
        sa.Column("siste_id", sa.BigInteger, nullable=True),
        sa.Column("antall_rader", sa.BigInteger, nullable=False, server_default="0"),
        sa.Column("start_hash", sa.CHAR(64), nullable=False),
        sa.Column("siste_hash", sa.CHAR(64), nullable=True),
        sa.UniqueConstraint("kjede", "periode", name="logg_periode_unik"),
        sa.CheckConstraint(f"kjede IN {KJEDER}", name="logg_periode_gyldig_kjede"),
        sa.CheckConstraint(f"status IN {PERIODESTATUS}", name="logg_periode_gyldig_status"),
        sa.CheckConstraint("periode ~ '^[0-9]{4}-[0-9]{2}(-r[0-9]+)?$'", name="logg_periode_format"),
        sa.CheckConstraint(
            "length(trim(nokkel_id)) > 0 AND length(nokkel_id) <= 100", name="logg_periode_nokkel_id"
        ),
        sa.CheckConstraint("antall_rader >= 0", name="logg_periode_antall_ikke_negativ"),
        sa.CheckConstraint(
            "start_hash ~ '^[0-9a-f]{64}$' AND (siste_hash IS NULL OR siste_hash ~ '^[0-9a-f]{64}$')",
            name="logg_periode_gyldig_hash",
        ),
        sa.CheckConstraint(
            "status = 'apen' OR (avsluttet IS NOT NULL AND siste_hash IS NOT NULL)",
            name="logg_periode_avsluttet_har_kontrollpunkt",
        ),
        sa.CheckConstraint(
            "status <> 'slettet' OR slettet IS NOT NULL",
            name="logg_periode_slettet_har_tid",
        ),
    )
    op.create_index(
        "logg_periode_en_apen",
        "logg_periode",
        ["kjede"],
        unique=True,
        postgresql_where=sa.text("status = 'apen'"),
    )

    op.add_column(
        "kjoring", sa.Column("periode_id", sa.BigInteger, sa.ForeignKey("logg_periode.id"), nullable=True)
    )
    op.create_index("kjoring_periode_id", "kjoring", ["periode_id", "id"])

    op.add_column(
        "styringslogg",
        sa.Column("periode_id", sa.BigInteger, sa.ForeignKey("logg_periode.id"), nullable=True),
    )
    op.create_index("styringslogg_periode_id", "styringslogg", ["periode_id", "id"])

    # --- logg_periode kan bare overgå apen -> avsluttet -> slettet, aldri slettes ---
    op.execute(
        """
        CREATE FUNCTION logg_periode_overgang() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'DELETE' THEN
                RAISE EXCEPTION 'logg_periode kan ikke slettes' USING ERRCODE = 'insufficient_privilege';
            END IF;
            IF OLD.status = 'slettet' THEN
                RAISE EXCEPTION 'slettet logg_periode % kan ikke endres', OLD.id
                    USING ERRCODE = 'insufficient_privilege';
            END IF;
            IF OLD.kjede <> NEW.kjede OR OLD.periode <> NEW.periode OR OLD.nokkel_id <> NEW.nokkel_id
               OR OLD.start_hash <> NEW.start_hash OR OLD.startet <> NEW.startet THEN
                RAISE EXCEPTION 'identiteten til logg_periode % kan ikke endres', OLD.id
                    USING ERRCODE = 'insufficient_privilege';
            END IF;
            IF OLD.status = 'apen' AND NEW.status = 'avsluttet' THEN
                RETURN NEW;
            END IF;
            IF OLD.status = 'avsluttet' AND NEW.status = 'slettet' THEN
                IF current_user = 'datasheet_api' THEN
                    RAISE EXCEPTION 'datasheet_api kan ikke slette loggperioder'
                        USING ERRCODE = 'insufficient_privilege';
                END IF;
                IF OLD.siste_hash <> NEW.siste_hash OR OLD.antall_rader <> NEW.antall_rader
                   OR OLD.avsluttet <> NEW.avsluttet THEN
                    RAISE EXCEPTION 'kontrollpunktet til logg_periode % kan ikke endres ved sletting', OLD.id
                        USING ERRCODE = 'insufficient_privilege';
                END IF;
                RETURN NEW;
            END IF;
            RAISE EXCEPTION 'ugyldig overgang for logg_periode %: % -> %', OLD.id, OLD.status, NEW.status
                USING ERRCODE = 'insufficient_privilege';
        END;
        $$
        """
    )
    op.execute(
        "CREATE TRIGGER logg_periode_bare_overgang BEFORE UPDATE OR DELETE ON logg_periode "
        "FOR EACH ROW EXECUTE FUNCTION logg_periode_overgang()"
    )
    op.execute(
        "CREATE TRIGGER logg_periode_ingen_tomming BEFORE TRUNCATE ON logg_periode "
        "FOR EACH STATEMENT EXECUTE FUNCTION bare_tillegg()"
    )

    # --- kjoring: bare tillegg, unntatt sletting av hel avsluttet periode (B26) ---
    op.execute(
        """
        CREATE OR REPLACE FUNCTION kjoring_bare_tillegg() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'DELETE'
               AND OLD.periode_id IS NOT NULL
               AND NULLIF(current_setting('datasheet.slett_periode_id', true), '') = OLD.periode_id::text
               AND EXISTS (
                   SELECT 1 FROM logg_periode p
                   WHERE p.id = OLD.periode_id AND p.kjede = 'kjoring' AND p.status = 'avsluttet'
               ) THEN
                RETURN OLD;
            END IF;
            RAISE EXCEPTION 'kjoring er bare tillegg: % er ikke tillatt', TG_OP
                USING ERRCODE = 'insufficient_privilege';
        END;
        $$
        """
    )

    # --- styringslogg: egen trigger med samme periodeunntak som kjoring (B26) ---
    op.execute(
        """
        CREATE FUNCTION styringslogg_bare_tillegg() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'DELETE'
               AND OLD.periode_id IS NOT NULL
               AND NULLIF(current_setting('datasheet.slett_periode_id', true), '') = OLD.periode_id::text
               AND EXISTS (
                   SELECT 1 FROM logg_periode p
                   WHERE p.id = OLD.periode_id AND p.kjede = 'styringslogg' AND p.status = 'avsluttet'
               ) THEN
                RETURN OLD;
            END IF;
            RAISE EXCEPTION 'styringslogg er bare tillegg: % er ikke tillatt', TG_OP
                USING ERRCODE = 'insufficient_privilege';
        END;
        $$
        """
    )
    op.execute("DROP TRIGGER styringslogg_ingen_endring ON styringslogg")
    op.execute(
        "CREATE TRIGGER styringslogg_ingen_endring BEFORE UPDATE OR DELETE ON styringslogg "
        "FOR EACH ROW EXECUTE FUNCTION styringslogg_bare_tillegg()"
    )

    # --- avvik: kan kun slettes sammen med avsluttet periode når avviket er behandlet (B26) ---
    op.execute(
        """
        CREATE OR REPLACE FUNCTION avvik_behandling() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'DELETE' THEN
                IF OLD.behandlet IS NOT NULL
                   AND EXISTS (
                       SELECT 1
                       FROM kjoring k
                       JOIN logg_periode p ON p.id = k.periode_id
                       WHERE k.id = OLD.kjoring_id
                         AND p.kjede = 'kjoring'
                         AND p.status = 'avsluttet'
                         AND NULLIF(current_setting('datasheet.slett_periode_id', true), '') = p.id::text
                   ) THEN
                    RETURN OLD;
                END IF;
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

    # --- roller og rettigheter ---
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'datasheet_vedlikehold') THEN
                CREATE ROLE datasheet_vedlikehold NOLOGIN;
            END IF;
        END
        $$
        """
    )
    op.execute(
        "GRANT SELECT, INSERT, UPDATE (status, avsluttet, forste_id, siste_id, antall_rader, siste_hash) "
        "ON logg_periode TO datasheet_api"
    )
    op.execute("GRANT USAGE ON SEQUENCE logg_periode_id_seq TO datasheet_api")

    op.execute("GRANT USAGE ON SCHEMA public TO datasheet_vedlikehold")
    op.execute(
        "GRANT SELECT, INSERT, UPDATE (status, avsluttet, slettet, forste_id, siste_id, antall_rader, siste_hash) "
        "ON logg_periode TO datasheet_vedlikehold"
    )
    op.execute("GRANT USAGE ON SEQUENCE logg_periode_id_seq TO datasheet_vedlikehold")
    op.execute("GRANT SELECT, DELETE ON kjoring, styringslogg, avvik TO datasheet_vedlikehold")


def downgrade() -> None:
    op.execute("REVOKE ALL ON kjoring, styringslogg, avvik, logg_periode FROM datasheet_vedlikehold")
    op.execute("REVOKE ALL ON SEQUENCE logg_periode_id_seq FROM datasheet_vedlikehold")
    op.execute("REVOKE USAGE ON SCHEMA public FROM datasheet_vedlikehold")
    op.execute("REVOKE ALL ON SEQUENCE logg_periode_id_seq FROM datasheet_api")
    op.execute("REVOKE ALL ON logg_periode FROM datasheet_api")

    op.execute(
        """
        CREATE OR REPLACE FUNCTION avvik_behandling() RETURNS trigger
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
    op.execute("DROP TRIGGER styringslogg_ingen_endring ON styringslogg")
    op.execute(
        "CREATE TRIGGER styringslogg_ingen_endring BEFORE UPDATE OR DELETE ON styringslogg "
        "FOR EACH ROW EXECUTE FUNCTION bare_tillegg()"
    )
    op.execute("DROP FUNCTION styringslogg_bare_tillegg()")
    op.execute(
        """
        CREATE OR REPLACE FUNCTION kjoring_bare_tillegg() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'kjoring er bare tillegg: % er ikke tillatt', TG_OP
                USING ERRCODE = 'insufficient_privilege';
        END;
        $$
        """
    )
    op.execute("DROP TRIGGER logg_periode_ingen_tomming ON logg_periode")
    op.execute("DROP TRIGGER logg_periode_bare_overgang ON logg_periode")
    op.execute("DROP FUNCTION logg_periode_overgang()")

    op.drop_index("styringslogg_periode_id", table_name="styringslogg")
    op.drop_column("styringslogg", "periode_id")
    op.drop_index("kjoring_periode_id", table_name="kjoring")
    op.drop_column("kjoring", "periode_id")
    op.drop_index("logg_periode_en_apen", table_name="logg_periode")
    op.drop_table("logg_periode")
