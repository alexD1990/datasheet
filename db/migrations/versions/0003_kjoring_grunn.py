"""Grunnen til at et forsøk ble avvist, i revisjonsloggen.

Revisjon: 0003
Forrige: 0002
Laget: 2026-12-10

`kjoring.grunn` er meldingen brukeren fikk da forsøket ble avvist (status `avvist`), for eksempel at
grensen for avviste forsøk er nådd. Tom for andre statuser. Feltet er med i hash-kjeden når det er
satt (se `api/app/logg.py`).

Bare utvidelse: forrige versjon av API-et skriver ikke feltet og fungerer som før.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("kjoring", sa.Column("grunn", sa.Text, nullable=True))
    op.create_check_constraint("grunn_kort", "kjoring", "length(grunn) <= 1000")


def downgrade() -> None:
    op.drop_constraint("grunn_kort", "kjoring", type_="check")
    op.drop_column("kjoring", "grunn")
