"""Utvidede nøkkeltyper: regnr, kundenr og varenr (D1).

Revisjon: 0007
Forrige: 0006
Laget: 2026-12-26

Utvider CHECK-avgrensningene på `sporring_versjon.inn_nokkeltype`, `parameter.type` og
`overvaket_nokkel.nokkeltype` slik at berikelse og parametere også støtter kjennemerke (`regnr`),
kundenummer (`kundenr`) og varenummer (`varenr`) i tillegg til `fnr`, `orgnr` og `kontonr`.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

GAMLE_NOKKELTYPER = "('fnr', 'orgnr', 'kontonr')"
NYE_NOKKELTYPER = "('fnr', 'orgnr', 'kontonr', 'regnr', 'kundenr', 'varenr')"
GAMLE_PARAMETERTYPER = "('tekst', 'tall', 'dato', 'fnr', 'orgnr', 'kontonr')"
NYE_PARAMETERTYPER = "('tekst', 'tall', 'dato', 'fnr', 'orgnr', 'kontonr', 'regnr', 'kundenr', 'varenr')"


def upgrade() -> None:
    op.drop_constraint("gyldig_nokkeltype", "sporring_versjon", type_="check")
    op.create_check_constraint(
        "gyldig_nokkeltype",
        "sporring_versjon",
        f"inn_nokkeltype IS NULL OR inn_nokkeltype IN {NYE_NOKKELTYPER}",
    )

    op.drop_constraint("gyldig_type", "parameter", type_="check")
    op.create_check_constraint("gyldig_type", "parameter", f"type IN {NYE_PARAMETERTYPER}")

    op.drop_constraint("gyldig_nokkeltype", "overvaket_nokkel", type_="check")
    op.create_check_constraint("gyldig_nokkeltype", "overvaket_nokkel", f"nokkeltype IN {NYE_NOKKELTYPER}")


def downgrade() -> None:
    op.drop_constraint("gyldig_nokkeltype", "overvaket_nokkel", type_="check")
    op.create_check_constraint("gyldig_nokkeltype", "overvaket_nokkel", f"nokkeltype IN {GAMLE_NOKKELTYPER}")

    op.drop_constraint("gyldig_type", "parameter", type_="check")
    op.create_check_constraint("gyldig_type", "parameter", f"type IN {GAMLE_PARAMETERTYPER}")

    op.drop_constraint("gyldig_nokkeltype", "sporring_versjon", type_="check")
    op.create_check_constraint(
        "gyldig_nokkeltype",
        "sporring_versjon",
        f"inn_nokkeltype IS NULL OR inn_nokkeltype IN {GAMLE_NOKKELTYPER}",
    )
