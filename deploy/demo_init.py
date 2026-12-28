"""Idempotent oppstartsinitialisering for skyhostet demo (Render + Neon).

Kjøres kun når DATASHEET_DEMO_AUTO_INIT=1. Initialiserer metadatabasen, laster syntetiske
varehusdata over vanlig Postgres-tilkobling (fungerer også på Neon uten CREATEROLE eller
server-side COPY) og legger inn demospørringene. Hopper over steg som allerede er utført.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import psycopg
from alembic.config import Config
from alembic.script import ScriptDirectory

VAREHUS_DATA = Path("/varehus-data")
VAREHUS_SQL = Path("/srv/demo-init/varehus-sql")
LAG_SPORRINGER = Path("/srv/demo-init/lag_demosporringer.py")

CSV_TABELLER = [
    ("person", "id, fnr, fornavn, etternavn, fodselsdato, adresse, postnr, poststed", "person.csv"),
    (
        "virksomhet",
        "id, orgnr, navn, orgform, bransje, stiftet, opphort, adresse, postnr, poststed",
        "virksomhet.csv",
    ),
    ("konto", "id, kontonummer, bank, kontotype, opprettet", "konto.csv"),
    ("konto_eier", "id, konto_id, person_id, virksomhet_id, gyldig_fra, gyldig_til", "konto_eier.csv"),
    ("rolle", "id, person_id, virksomhet_id, rolle, eierandel, gyldig_fra, gyldig_til", "rolle.csv"),
    (
        "person_relasjon",
        "id, person_id, relatert_person_id, relasjon, gyldig_fra, gyldig_til",
        "person_relasjon.csv",
    ),
]


def _psycopg_url(url: str) -> str:
    ren = url.strip().strip('"').strip("'")
    return ren.replace("postgresql+psycopg://", "postgresql://", 1)


def _filtrer_roller_sql(sql: str) -> str:
    # Fjerner DO $$ ... CREATE ROLE ... END $$; blokker og GRANT/REVOKE til datasheet_api/datasheet_vedlikehold
    # når managed Postgres (f.eks. Neon Free) ikke gir brukeren CREATEROLE.
    uten_do = re.sub(
        r"DO\s+\$\$.*?CREATE\s+ROLE\s+datasheet_(?:api|vedlikehold).*?END\s+\$\$\s*;",
        "",
        sql,
        flags=re.IGNORECASE | re.DOTALL,
    )
    linjer = []
    for linje in uten_do.splitlines():
        if re.search(r"\b(?:GRANT|REVOKE)\b.*\bdatasheet_(?:api|vedlikehold)\b", linje, flags=re.IGNORECASE):
            continue
        linjer.append(linje)
    return "\n".join(linjer)


def _alembic_head(api_mappe: Path = Path("/srv/api")) -> str:
    head = ScriptDirectory.from_config(Config(str(api_mappe / "alembic.ini"))).get_current_head()
    if head is None:
        raise RuntimeError("Fant ingen Alembic head-revisjon")
    return head


def _gjeldende_revisjon(cur: psycopg.Cursor[Any]) -> str | None:
    cur.execute("SELECT to_regclass('public.alembic_version')")
    rad = cur.fetchone()
    if rad is None or rad[0] is None:
        return None
    cur.execute("SELECT version_num FROM alembic_version LIMIT 1")
    versjon = cur.fetchone()
    return str(versjon[0]) if versjon is not None else None


def init_metadata(metadata_url: str) -> None:
    pg_url = _psycopg_url(metadata_url)
    with psycopg.connect(pg_url) as conn:
        with conn.cursor() as cur:
            gjeldende = _gjeldende_revisjon(cur)
            cur.execute("SELECT rolcreaterole OR rolsuper FROM pg_roles WHERE rolname = current_user")
            rolle_rad = cur.fetchone()
            kan_lage_roller = bool(rolle_rad and rolle_rad[0])

    head = _alembic_head()
    if gjeldende == head:
        print(f"[demo_init] Metadatabasen er allerede oppdatert (revisjon {gjeldende}).", flush=True)
        return

    if kan_lage_roller:
        print(f"[demo_init] Kjører alembic upgrade head ({gjeldende or 'ny'} -> {head})...", flush=True)
        subprocess.run(["alembic", "upgrade", "head"], cwd="/srv/api", check=True)  # noqa: S603, S607
        return

    maal = f"{gjeldende}:head" if gjeldende else "head"
    print(
        f"[demo_init] Managed Postgres uten CREATEROLE oppdaget – kjører migreringer ({maal}) "
        "uten egne roller...",
        flush=True,
    )
    res = subprocess.run(  # noqa: S603
        ["alembic", "upgrade", maal, "--sql"],  # noqa: S607
        cwd="/srv/api",
        check=True,
        capture_output=True,
        text=True,
    )
    ren_sql = _filtrer_roller_sql(res.stdout)
    if ren_sql.strip():
        with psycopg.connect(pg_url, autocommit=True) as conn:
            with conn.cursor() as cur:
                cur.execute(ren_sql)
    print(f"[demo_init] Metadatabasen er migrert til revisjon {head}.", flush=True)


def init_varehus(varehus_url: str) -> None:
    pg_url = _psycopg_url(varehus_url)
    with psycopg.connect(pg_url, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT to_regclass('public.person')")
            if cur.fetchone()[0] is None:
                print("[demo_init] Oppretter grunnskjema i demo-varehuset...", flush=True)
                cur.execute((VAREHUS_SQL / "01_skjema.sql").read_text(encoding="utf-8"))

                print("[demo_init] Laster syntetiske CSV-data inn i demo-varehuset...", flush=True)
                for tabell, kolonner, filnavn in CSV_TABELLER:
                    csv_sti = VAREHUS_DATA / filnavn
                    with cur.copy(
                        f"COPY {tabell} ({kolonner}) FROM STDIN WITH (FORMAT csv, HEADER true)"
                    ) as copy:
                        with csv_sti.open("rb") as f:
                            while chunk := f.read(65536):
                                copy.write(chunk)
                    cur.execute(
                        f"SELECT setval(pg_get_serial_sequence('{tabell}', 'id'), (SELECT max(id) FROM {tabell}))"  # noqa: S608
                    )
            else:
                print("[demo_init] Grunnskjema og CSV-data finnes allerede i demo-varehuset.", flush=True)

            cur.execute("SELECT schema_name FROM information_schema.schemata WHERE schema_name = 'datasheet'")
            if cur.fetchone() is None:
                print("[demo_init] Oppretter datasheet-views...", flush=True)
                cur.execute((VAREHUS_SQL / "03_datasheet.sql").read_text(encoding="utf-8"))

            cur.execute("SELECT to_regclass('bank_kreditt.konto_detalj')")
            if cur.fetchone()[0] is None:
                print("[demo_init] Oppretter bransjeskjemaer...", flush=True)
                cur.execute("SELECT 1 FROM pg_roles WHERE rolname = 'datasheet_leser'")
                har_leser = cur.fetchone() is not None
                bransje_sql = (VAREHUS_SQL / "05_bransjer.sql").read_text(encoding="utf-8")
                if not har_leser:
                    bransje_sql = "\n".join(
                        linje
                        for linje in bransje_sql.splitlines()
                        if not re.search(
                            r"\b(?:GRANT|REVOKE)\b.*\bdatasheet_leser\b", linje, flags=re.IGNORECASE
                        )
                    )
                cur.execute(bransje_sql)
            else:
                print("[demo_init] Bransjeskjemaer finnes allerede i demo-varehuset.", flush=True)
    print("[demo_init] Demo-varehuset er klart.", flush=True)


def init_sporringer(metadata_url: str) -> None:
    pg_url = _psycopg_url(metadata_url)
    with psycopg.connect(pg_url) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM sporring")
            antall = cur.fetchone()[0]
            if antall > 0:
                print(f"[demo_init] Demospørringer finnes allerede ({antall} stk.).", flush=True)
                return

    print("[demo_init] Legger inn demospørringer og tilganger...", flush=True)
    env = {**os.environ, "PYTHONPATH": "/srv/api"}
    subprocess.run([sys.executable, str(LAG_SPORRINGER)], cwd="/srv/api", env=env, check=True)  # noqa: S603
    print("[demo_init] Demospørringer er klare.", flush=True)


def main() -> None:
    metadata_url = os.environ["DATASHEET_METADATA_URL"]
    varehus_url = os.environ["DATASHEET_VAREHUS_URL"]
    init_metadata(metadata_url)
    init_varehus(varehus_url)
    init_sporringer(metadata_url)


if __name__ == "__main__":
    main()
