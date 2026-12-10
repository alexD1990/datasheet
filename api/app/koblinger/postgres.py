"""Kobling til PostgreSQL: utvikling, test og demo (B4).

- Skrivebeskyttet transaksjon (`SET TRANSACTION READ ONLY`) i tillegg til en lesebruker.
- Tidsavbrudd med `statement_timeout`, bare for transaksjonen.
- Merking: `application_name = datasheet:<kjøring-ID>`, synlig i `pg_stat_activity` og loggen.
- Nøkkellisten bindes som én matrise: `WHERE fnr = ANY(:nokler)`.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import Connection, text
from sqlalchemy.exc import DBAPIError

from .grensesnitt import Kobling


class PostgresKobling(Kobling):
    dialekt = "postgres"
    nokkel_bolk = None

    def _engine_valg(self) -> dict[str, Any]:
        return {"pool_pre_ping": True, "connect_args": {"connect_timeout": 5}}

    def _start(self, conn: Connection, tidsavbrudd_s: float, kjoring_id: uuid.UUID) -> None:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        conn.execute(
            text(
                "SELECT set_config('statement_timeout', :ms, true), "
                "set_config('application_name', :navn, true)"
            ),
            {"ms": str(max(1, int(tidsavbrudd_s * 1000))), "navn": f"datasheet:{kjoring_id}"},
        )

    def _er_tidsavbrudd(self, feil: DBAPIError) -> bool:
        return getattr(feil.orig, "sqlstate", None) == "57014"  # query_canceled
