"""Sikkerhetsutbedringer: fireøyne-bidragsytere, styringslogg-handlinger og nokkel_id på overvåkede nøkler.

Revisjon: 0008
Forrige: 0007
Laget: 2026-12-27

1. Oppretter tabellen `versjon_bidragsyter` og triggeren `sporring_versjon_fireoyne` slik at ingen
   som har opprettet, endret eller sendt inn en versjon kan godkjenne den selv (D2).
2. Utvider `styringslogg.gyldig_handling` med `sql_test`, `tilgang_gitt`, `tilgang_endret` og
   `tilgang_fjernet` (D1, D3).
3. Legger til `nokkel_id` på `overvaket_nokkel` slik at nøkkelbytte kan oppdages og varsles.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

GAMLE_HANDLINGER = (
    "('logg_sok', 'logg_eksport', 'logg_verifisering', 'statistikk', 'avvik_sok', 'avvik_behandlet', "
    "'styringslogg_sok', 'overvaket_endret')"
)
NYE_HANDLINGER = (
    "('logg_sok', 'logg_eksport', 'logg_verifisering', 'statistikk', 'avvik_sok', 'avvik_behandlet', "
    "'styringslogg_sok', 'overvaket_endret', 'sql_test', 'tilgang_gitt', 'tilgang_endret', 'tilgang_fjernet')"
)


def upgrade() -> None:
    op.create_table(
        "versjon_bidragsyter",
        sa.Column(
            "versjon_id",
            sa.Integer,
            sa.ForeignKey("sporring_versjon.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("bruker_id", sa.Text, nullable=False),
        sa.Column("registrert", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("versjon_id", "bruker_id"),
    )
    op.execute(
        "INSERT INTO versjon_bidragsyter (versjon_id, bruker_id) "
        "SELECT id, opprettet_av FROM sporring_versjon "
        "ON CONFLICT (versjon_id, bruker_id) DO NOTHING"
    )
    op.execute("GRANT SELECT, INSERT ON versjon_bidragsyter TO datasheet_api")

    op.execute(
        """
        CREATE FUNCTION sjekk_fireoyne() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF NEW.godkjent_av IS NOT NULL THEN
                IF NEW.godkjent_av = NEW.opprettet_av OR EXISTS (
                    SELECT 1 FROM versjon_bidragsyter
                    WHERE versjon_id = NEW.id AND bruker_id = NEW.godkjent_av
                ) THEN
                    RAISE EXCEPTION 'fireøyneprinsippet: % kan ikke godkjenne versjon % etter å ha bidratt til den',
                        NEW.godkjent_av, NEW.id
                        USING ERRCODE = 'insufficient_privilege';
                END IF;
            END IF;
            RETURN NEW;
        END;
        $$
        """
    )
    op.execute(
        "CREATE TRIGGER sporring_versjon_fireoyne BEFORE INSERT OR UPDATE ON sporring_versjon "
        "FOR EACH ROW EXECUTE FUNCTION sjekk_fireoyne()"
    )

    op.drop_constraint("gyldig_handling", "styringslogg", type_="check")
    op.create_check_constraint("gyldig_handling", "styringslogg", f"handling IN {NYE_HANDLINGER}")

    op.add_column(
        "overvaket_nokkel",
        sa.Column("nokkel_id", sa.Text, nullable=False, server_default="default"),
    )


def downgrade() -> None:
    op.drop_column("overvaket_nokkel", "nokkel_id")

    op.drop_constraint("gyldig_handling", "styringslogg", type_="check")
    op.execute(
        f"ALTER TABLE styringslogg ADD CONSTRAINT gyldig_handling CHECK (handling IN {GAMLE_HANDLINGER}) NOT VALID"
    )

    op.execute("DROP TRIGGER IF EXISTS sporring_versjon_fireoyne ON sporring_versjon")
    op.execute("DROP FUNCTION IF EXISTS sjekk_fireoyne()")
    op.execute("REVOKE ALL ON versjon_bidragsyter FROM datasheet_api")
    op.drop_table("versjon_bidragsyter")
