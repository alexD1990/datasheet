"""CLI for loggvedlikehold: avslutning av perioder, kontrollpunkter og sletting (B14, B15, B26, B27).

Kjøres som egen jobb (for eksempel Kubernetes CronJob) med vedlikeholdsbrukeren i
`DATASHEET_VEDLIKEHOLD_METADATA_URL` (faller tilbake til `DATASHEET_METADATA_URL` for `avslutt` og
`kontrollpunkt`):

    python -m app.loggvedlikehold avslutt [--tidlig]
    python -m app.loggvedlikehold kontrollpunkt
    python -m app.loggvedlikehold slett
"""

from __future__ import annotations

import argparse
import os
import sys

from sqlalchemy import create_engine

from .loggperiode import avslutt_perioder, send_kontrollpunkter, slett_utlopte_perioder


def _url(trenger_vedlikehold: bool) -> str:
    url = os.environ.get("DATASHEET_VEDLIKEHOLD_METADATA_URL")
    if not url and not trenger_vedlikehold:
        url = os.environ.get("DATASHEET_METADATA_URL")
    if not url:
        navn = "DATASHEET_VEDLIKEHOLD_METADATA_URL" if trenger_vedlikehold else "DATASHEET_METADATA_URL"
        raise SystemExit(f"Mangler miljøvariabelen {navn}")
    return url


def _lagringstid() -> int | None:
    ra = os.environ.get("DATASHEET_LOGG_LAGRINGSTID_MANEDER", "").strip()
    if not ra:
        return None
    verdi = int(ra)
    if verdi < 1:
        raise SystemExit("DATASHEET_LOGG_LAGRINGSTID_MANEDER må være minst 1")
    return verdi


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.loggvedlikehold")
    sub = parser.add_subparsers(dest="kommando", required=True)

    p_avslutt = sub.add_parser("avslutt", help="Avslutt åpne perioder fra tidligere måneder")
    p_avslutt.add_argument(
        "--tidlig", action="store_true", help="Avslutt inneværende periode tidlig (nødrotasjon)"
    )

    sub.add_parser("kontrollpunkt", help="Skriv kontrollpunkter for begge kjedene som JSON til stdout")
    sub.add_parser("slett", help="Slett avsluttede perioder eldre enn DATASHEET_LOGG_LAGRINGSTID_MANEDER")

    args = parser.parse_args(argv)
    engine = create_engine(_url(args.kommando == "slett"))
    try:
        if args.kommando == "avslutt":
            avslutt_perioder(engine, tidlig=args.tidlig)
            return 0
        if args.kommando == "kontrollpunkt":
            send_kontrollpunkter(engine)
            return 0
        res = slett_utlopte_perioder(engine, _lagringstid())
        for b in res.blokkert:
            print(f"STOPPET ({b.kjede}): {b.grunn}", file=sys.stderr)
        return 2 if res.blokkert else 0
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
