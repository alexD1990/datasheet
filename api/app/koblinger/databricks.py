"""Kobling til Azure Databricks SQL warehouse (B4).

Krever den valgfrie pakken `databricks` (`databricks-sqlalchemy`), som er med i API-bildet.
Adressen leses fra miljøvariabelen `hemmelighet_ref` peker på, på formen
`databricks://token:<token>@<vert>?http_path=<sti>&catalog=<katalog>&schema=datasheet`.

- Ingen skrivebeskyttet transaksjon på plattformen: sperren er tjenestekontoen, som bare har
  SELECT på views i skjemaet `datasheet` i Unity Catalog, og SQL-kontrollen.
- Tidsavbrudd med `SET STATEMENT_TIMEOUT` for økten.
- Merking: en kommentar først i SQL-en, `/* datasheet kjoring_id=<uuid> */`, som vises i
  spørringshistorikken. Kjørings-ID-en lages av API-et og er alltid en UUID.
- Nøkkellisten deles i bolker. `IN (:nokler)` skrives om med sqlglot til `IN (:nokler_0, ...)`;
  bare parameternavn lages, verdiene bindes som vanlig.
"""

from __future__ import annotations

import uuid
from typing import Any

import sqlglot
from sqlalchemy import Connection, text
from sqlalchemy.exc import DBAPIError
from sqlglot import exp

from .grensesnitt import Kobling, KoblingsFeil


class DatabricksKobling(Kobling):
    dialekt = "databricks"
    nokkel_bolk = 1000

    def _start(self, conn: Connection, tidsavbrudd_s: float, kjoring_id: uuid.UUID) -> None:
        sekunder = max(1, int(tidsavbrudd_s))
        conn.execute(text(f"SET STATEMENT_TIMEOUT = {sekunder}"))

    def _forbered(
        self, sql: str, parametre: dict[str, Any], kjoring_id: uuid.UUID
    ) -> tuple[str, dict[str, Any]]:
        merke = f"/* datasheet kjoring_id={uuid.UUID(str(kjoring_id))} */\n"
        if "nokler" not in parametre:
            return merke + sql, parametre
        nokler = list(parametre["nokler"])
        bundet = {k: v for k, v in parametre.items() if k != "nokler"}
        tre = sqlglot.parse_one(sql, read="databricks")
        for p in list(tre.find_all(exp.Placeholder)):
            if p.name != "nokler":
                continue
            if not isinstance(p.parent, exp.In) or len(p.parent.expressions) != 1:
                raise KoblingsFeil("på Databricks må nøkkellisten stå som IN (:nokler)")
            if nokler:
                p.parent.set("expressions", [exp.Placeholder(this=f"nokler_{i}") for i in range(len(nokler))])
            else:
                p.parent.replace(exp.false())  # tom liste: ingen treff
        bundet.update({f"nokler_{i}": v for i, v in enumerate(nokler)})
        return merke + tre.sql(dialect="databricks"), bundet

    def _er_tidsavbrudd(self, feil: DBAPIError) -> bool:
        tekst = str(feil.orig).lower()
        return "timeout" in tekst or "timed out" in tekst
