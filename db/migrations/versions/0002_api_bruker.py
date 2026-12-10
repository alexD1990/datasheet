"""Databasebrukeren API-et kjører med (B9).

Revisjon: 0002
Forrige: 0001
Laget: 2026-12-10

Migreringene kjører med en bruker som eier skjemaet. API-et kjører med `datasheet_api`, som ikke
eier noe og bare har de rettighetene fase 1 trenger:

- `SELECT` på katalogtabellene (`sporring`, `sporring_versjon`, `parameter`, `tilgang`, `kobling`).
- `SELECT` og `INSERT` på `kjoring` (lese kjeden og legge til). Aldri `UPDATE`/`DELETE`/`TRUNCATE`.

Fordi `datasheet_api` ikke eier tabellene, kan den heller ikke slå av triggerne.

Migreringen lager rollen uten innlogging hvis den mangler. Innlogging og passord settes av driften
(i compose: `deploy/metadata/api-bruker.sh`), aldri her.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

KATALOG = ("sporring", "sporring_versjon", "parameter", "tilgang", "kobling")


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'datasheet_api') THEN
                CREATE ROLE datasheet_api NOLOGIN;
            END IF;
        END
        $$
        """
    )
    op.execute("GRANT USAGE ON SCHEMA public TO datasheet_api")
    op.execute(f"GRANT SELECT ON {', '.join(KATALOG)} TO datasheet_api")
    op.execute("GRANT SELECT, INSERT ON kjoring TO datasheet_api")
    op.execute("GRANT USAGE ON SEQUENCE kjoring_id_seq TO datasheet_api")


def downgrade() -> None:
    # Rollen kan være i bruk i andre databaser i samme klynge, så den slettes ikke.
    op.execute("REVOKE ALL ON SEQUENCE kjoring_id_seq FROM datasheet_api")
    op.execute(f"REVOKE ALL ON {', '.join(KATALOG)}, kjoring FROM datasheet_api")
    op.execute("REVOKE USAGE ON SCHEMA public FROM datasheet_api")
