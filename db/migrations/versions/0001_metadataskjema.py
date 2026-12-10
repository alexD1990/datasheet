"""Metadataskjema for MVP: sju tabeller, uforanderlig kjøringslogg og låste publiserte versjoner.

Revisjon: 0001
Forrige: <ingen>
Laget: 2026-12-10

Regler som håndheves i databasen, ikke bare i API-et:

- `kjoring` er bare tillegg: en trigger avviser UPDATE, DELETE og TRUNCATE. Hash-kjeden
  (`forrige_hash`, `hash`) fylles av API-et; `sql_hash` er SHA-256 av SQL-teksten som ble kjørt.
- En spørringsversjon er låst så snart den ikke lenger er et utkast (B9). Nye versjoner må
  være utkast. Bare disse statusovergangene er lov, og de kan ikke endre andre felt enn
  status og godkjenningsfeltene (`godkjent_av`, `godkjent`):
  `utkast → til_godkjenning`, `til_godkjenning → utkast` (avvist),
  `til_godkjenning → publisert` (godkjent) og `publisert → trukket`.
  Godkjenningsfeltene settes bare ved publisering. Bare utkast kan slettes.
  Parameterne er låst på samme måte.
- Ingen kan godkjenne sin egen versjon: `godkjent_av <> opprettet_av`. Begge feltene
  inneholder brukerens stabile ID (`bruker_id`, se B10).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NOKKELTYPER = "('fnr', 'orgnr', 'kontonr')"
PARAMETERTYPER = "('tekst', 'tall', 'dato', 'fnr', 'orgnr', 'kontonr')"
VERSJONSSTATUS = "('utkast', 'til_godkjenning', 'publisert', 'trukket')"
KJORINGSSTATUS = "('ok', 'feil', 'avvist', 'tidsavbrudd')"
ALVORLIGHET = "('lav', 'middels', 'hoy')"


def _opprettet() -> sa.Column:
    return sa.Column("opprettet", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())


def upgrade() -> None:
    op.create_table(
        "kobling",
        sa.Column("id", sa.Integer, sa.Identity(), primary_key=True),
        sa.Column("navn", sa.Text, nullable=False, unique=True),
        sa.Column("dialekt", sa.Text, nullable=False),
        # Navnet på hemmeligheten i miljø eller hemmelighetslager, aldri selve passordet.
        sa.Column("hemmelighet_ref", sa.Text, nullable=False),
        _opprettet(),
    )

    op.create_table(
        "sporring",
        sa.Column("id", sa.Integer, sa.Identity(), primary_key=True),
        sa.Column("navn", sa.Text, nullable=False, unique=True),
        sa.Column("beskrivelse", sa.Text, nullable=False, server_default=""),
        sa.Column("domene", sa.Text, nullable=True),
        sa.Column("eier", sa.Text, nullable=False),
        _opprettet(),
    )

    op.create_table(
        "sporring_versjon",
        sa.Column("id", sa.Integer, sa.Identity(), primary_key=True),
        sa.Column("sporring_id", sa.Integer, sa.ForeignKey("sporring.id"), nullable=False),
        sa.Column("versjon", sa.Integer, nullable=False),
        sa.Column("sql", sa.Text, nullable=False),
        sa.Column("kobling_id", sa.Integer, sa.ForeignKey("kobling.id"), nullable=False),
        sa.Column("status", sa.Text, nullable=False, server_default="utkast"),
        sa.Column("inn_nokkeltype", sa.Text, nullable=True),
        sa.Column("dataklasse", sa.Text, nullable=False),
        sa.Column("opprettet_av", sa.Text, nullable=False),
        _opprettet(),
        sa.Column("godkjent_av", sa.Text, nullable=True),
        sa.Column("godkjent", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("sporring_id", "versjon"),
        sa.CheckConstraint("versjon > 0", name="versjon_positiv"),
        sa.CheckConstraint(f"status IN {VERSJONSSTATUS}", name="gyldig_status"),
        sa.CheckConstraint(
            f"inn_nokkeltype IS NULL OR inn_nokkeltype IN {NOKKELTYPER}", name="gyldig_nokkeltype"
        ),
        sa.CheckConstraint(
            "status NOT IN ('publisert', 'trukket') OR (godkjent_av IS NOT NULL AND godkjent IS NOT NULL)",
            name="publisert_er_godkjent",
        ),
        sa.CheckConstraint(
            "godkjent_av IS NULL OR godkjent_av <> opprettet_av", name="ikke_egen_godkjenning"
        ),
    )
    # Høyst én publisert versjon per spørring.
    op.create_index(
        "en_publisert_per_sporring",
        "sporring_versjon",
        ["sporring_id"],
        unique=True,
        postgresql_where=sa.text("status = 'publisert'"),
    )

    op.create_table(
        "parameter",
        sa.Column("id", sa.Integer, sa.Identity(), primary_key=True),
        sa.Column("versjon_id", sa.Integer, sa.ForeignKey("sporring_versjon.id"), nullable=False),
        sa.Column("navn", sa.Text, nullable=False),
        sa.Column("type", sa.Text, nullable=False),
        sa.Column("pakrevd", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("er_liste", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("beskrivelse", sa.Text, nullable=False, server_default=""),
        sa.UniqueConstraint("versjon_id", "navn"),
        sa.CheckConstraint(f"type IN {PARAMETERTYPER}", name="gyldig_type"),
        sa.CheckConstraint("navn ~ '^[a-z][a-z0-9_]*$'", name="gyldig_navn"),
    )

    op.create_table(
        "tilgang",
        sa.Column("id", sa.Integer, sa.Identity(), primary_key=True),
        sa.Column("sporring_id", sa.Integer, sa.ForeignKey("sporring.id"), nullable=False),
        sa.Column("ad_gruppe", sa.Text, nullable=False),
        sa.Column("krever_formaal", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("maks_rader", sa.Integer, nullable=False, server_default="1000"),
        sa.UniqueConstraint("sporring_id", "ad_gruppe"),
        sa.CheckConstraint("maks_rader > 0", name="maks_rader_positiv"),
    )

    op.create_table(
        "kjoring",
        sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column(
            "kjoring_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
            unique=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("tid", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        # Stabil ID fra tokenet (Entra: oid, Keycloak: sub) og visningsnavnet på kjøringstidspunktet.
        sa.Column("bruker_id", sa.Text, nullable=False),
        sa.Column("bruker", sa.Text, nullable=False),
        sa.Column("versjon_id", sa.Integer, sa.ForeignKey("sporring_versjon.id"), nullable=False),
        sa.Column("parametre", postgresql.JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("formaal", sa.Text, nullable=True),
        sa.Column("antall_rader", sa.Integer, nullable=True),
        sa.Column("varighet_ms", sa.Integer, nullable=True),
        sa.Column("status", sa.Text, nullable=False),
        # SHA-256 (heksadesimal) av SQL-teksten som faktisk ble kjørt. Er med i hash-kjeden.
        sa.Column("sql_hash", sa.CHAR(64), nullable=False),
        # SHA-256 i heksadesimal. Første rad i kjeden har forrige_hash = 64 nuller.
        # Unik, så kjeden ikke kan forgrene seg: hver rad har høyst én etterfølger.
        sa.Column("forrige_hash", sa.CHAR(64), nullable=False, unique=True),
        sa.Column("hash", sa.CHAR(64), nullable=False, unique=True),
        sa.CheckConstraint(f"status IN {KJORINGSSTATUS}", name="gyldig_status"),
        sa.CheckConstraint(
            "forrige_hash ~ '^[0-9a-f]{64}$' AND hash ~ '^[0-9a-f]{64}$' AND sql_hash ~ '^[0-9a-f]{64}$'",
            name="gyldig_hash",
        ),
    )
    op.create_index("kjoring_tid", "kjoring", ["tid"])
    op.create_index("kjoring_bruker_tid", "kjoring", ["bruker_id", "tid"])

    op.create_table(
        "avvik",
        sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column("kjoring_id", sa.BigInteger, sa.ForeignKey("kjoring.id"), nullable=False),
        sa.Column("regel", sa.Text, nullable=False),
        sa.Column("alvorlighet", sa.Text, nullable=False),
        _opprettet(),
        sa.Column("behandlet_av", sa.Text, nullable=True),
        sa.Column("behandlet", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(f"alvorlighet IN {ALVORLIGHET}", name="gyldig_alvorlighet"),
    )

    # --- kjoring er bare tillegg ---
    op.execute(
        """
        CREATE FUNCTION kjoring_bare_tillegg() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'kjoring er bare tillegg: % er ikke tillatt', TG_OP
                USING ERRCODE = 'insufficient_privilege';
        END;
        $$
        """
    )
    op.execute(
        "CREATE TRIGGER kjoring_ingen_endring BEFORE UPDATE OR DELETE ON kjoring "
        "FOR EACH ROW EXECUTE FUNCTION kjoring_bare_tillegg()"
    )
    op.execute(
        "CREATE TRIGGER kjoring_ingen_tomming BEFORE TRUNCATE ON kjoring "
        "FOR EACH STATEMENT EXECUTE FUNCTION kjoring_bare_tillegg()"
    )

    # --- versjoner er låst når de ikke lenger er utkast ---
    op.execute(
        """
        CREATE FUNCTION sporring_versjon_laast() RETURNS trigger
        LANGUAGE plpgsql AS $$
        DECLARE
            overgang text;
        BEGIN
            IF TG_OP = 'INSERT' THEN
                IF NEW.status <> 'utkast' OR NEW.godkjent_av IS NOT NULL OR NEW.godkjent IS NOT NULL THEN
                    RAISE EXCEPTION 'en ny spørringsversjon må være et utkast uten godkjenning'
                        USING ERRCODE = 'insufficient_privilege';
                END IF;
                RETURN NEW;
            END IF;

            IF TG_OP = 'DELETE' THEN
                IF OLD.status <> 'utkast' THEN
                    RAISE EXCEPTION 'spørringsversjon % er % og låst: kan ikke slettes', OLD.id, OLD.status
                        USING ERRCODE = 'insufficient_privilege';
                END IF;
                RETURN OLD;
            END IF;

            -- UPDATE uten statusendring: bare utkast kan endres.
            IF NEW.status = OLD.status THEN
                IF OLD.status = 'utkast' THEN
                    IF NEW.godkjent_av IS NOT NULL OR NEW.godkjent IS NOT NULL THEN
                        RAISE EXCEPTION 'et utkast kan ikke være godkjent'
                            USING ERRCODE = 'insufficient_privilege';
                    END IF;
                    RETURN NEW;
                END IF;
                IF to_jsonb(NEW) = to_jsonb(OLD) THEN
                    RETURN NEW;
                END IF;
                RAISE EXCEPTION 'spørringsversjon % er % og låst: endringen er ikke tillatt', OLD.id, OLD.status
                    USING ERRCODE = 'insufficient_privilege';
            END IF;

            -- Statusovergang.
            overgang := OLD.status || ' -> ' || NEW.status;
            IF overgang NOT IN ('utkast -> til_godkjenning', 'til_godkjenning -> utkast',
                                'til_godkjenning -> publisert', 'publisert -> trukket') THEN
                RAISE EXCEPTION 'spørringsversjon % er låst: overgangen % er ikke tillatt', OLD.id, overgang
                    USING ERRCODE = 'insufficient_privilege';
            END IF;
            IF (to_jsonb(NEW) - ARRAY['status', 'godkjent_av', 'godkjent'])
               <> (to_jsonb(OLD) - ARRAY['status', 'godkjent_av', 'godkjent']) THEN
                RAISE EXCEPTION 'spørringsversjon % er låst: en statusovergang kan bare endre status og godkjenning',
                    OLD.id
                    USING ERRCODE = 'insufficient_privilege';
            END IF;
            IF overgang = 'publisert -> trukket'
               AND (NEW.godkjent_av IS DISTINCT FROM OLD.godkjent_av OR NEW.godkjent IS DISTINCT FROM OLD.godkjent) THEN
                RAISE EXCEPTION 'spørringsversjon % er låst: godkjenningen kan ikke endres', OLD.id
                    USING ERRCODE = 'insufficient_privilege';
            END IF;
            IF overgang IN ('utkast -> til_godkjenning', 'til_godkjenning -> utkast')
               AND (NEW.godkjent_av IS NOT NULL OR NEW.godkjent IS NOT NULL) THEN
                RAISE EXCEPTION 'spørringsversjon % er låst: godkjenning settes bare ved publisering', OLD.id
                    USING ERRCODE = 'insufficient_privilege';
            END IF;
            RETURN NEW;
        END;
        $$
        """
    )
    op.execute(
        "CREATE TRIGGER sporring_versjon_laas BEFORE INSERT OR UPDATE OR DELETE ON sporring_versjon "
        "FOR EACH ROW EXECUTE FUNCTION sporring_versjon_laast()"
    )
    op.execute(
        """
        CREATE FUNCTION parameter_laast() RETURNS trigger
        LANGUAGE plpgsql AS $$
        DECLARE
            versjoner integer[];
        BEGIN
            IF TG_OP = 'INSERT' THEN
                versjoner := ARRAY[NEW.versjon_id];
            ELSIF TG_OP = 'UPDATE' THEN
                versjoner := ARRAY[OLD.versjon_id, NEW.versjon_id];
            ELSE
                versjoner := ARRAY[OLD.versjon_id];
            END IF;
            IF EXISTS (SELECT 1 FROM sporring_versjon
                       WHERE id = ANY(versjoner) AND status <> 'utkast') THEN
                RAISE EXCEPTION 'parametere er låst når versjonen ikke lenger er et utkast'
                    USING ERRCODE = 'insufficient_privilege';
            END IF;
            IF TG_OP = 'DELETE' THEN
                RETURN OLD;
            END IF;
            RETURN NEW;
        END;
        $$
        """
    )
    op.execute(
        "CREATE TRIGGER parameter_laas BEFORE INSERT OR UPDATE OR DELETE ON parameter "
        "FOR EACH ROW EXECUTE FUNCTION parameter_laast()"
    )


def downgrade() -> None:
    op.drop_table("avvik")
    op.drop_table("kjoring")
    op.drop_table("tilgang")
    op.drop_table("parameter")
    op.drop_table("sporring_versjon")
    op.drop_table("sporring")
    op.drop_table("kobling")
    op.execute("DROP FUNCTION kjoring_bare_tillegg()")
    op.execute("DROP FUNCTION sporring_versjon_laast()")
    op.execute("DROP FUNCTION parameter_laast()")
