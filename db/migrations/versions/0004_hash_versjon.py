"""Versjonen av hash-utvalget per rad i revisjonsloggen (B15).

Revisjon: 0004
Forrige: 0003
Laget: 2026-12-10

`kjoring.hash_versjon` sier hvordan `hash` er beregnet (se `api/app/logg.py`). Versjon 2 er
HMAC-SHA256 med en nøkkel utenfor databasen. Eksisterende rader, og rader fra en API-versjon som
ikke setter feltet, får 1 (ren SHA-256). Verifiseringen avviser versjoner den ikke kjenner, også 1.

Bare utvidelse: standardverdien gjør at forrige versjon av API-et kan skrive som før.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("kjoring", sa.Column("hash_versjon", sa.SmallInteger, nullable=False, server_default="1"))


def downgrade() -> None:
    op.drop_column("kjoring", "hash_versjon")
