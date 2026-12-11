"""Demoskriptet: alle kjøringer det lager, skal kunne kjennes igjen i loggen på «Demo:» i formålet.

Sjekken leser skriptet statisk (uten database), så den går også uten Postgres.
"""

from __future__ import annotations

import ast
from pathlib import Path

SKRIPT = Path(__file__).resolve().parents[2] / "demo" / "sporringer" / "lag_demosporringer.py"


def test_alle_kjoringer_i_demoskriptet_har_formaal_som_starter_med_demo() -> None:
    tre = ast.parse(SKRIPT.read_text(encoding="utf-8"))
    kall = [
        n
        for n in ast.walk(tre)
        if isinstance(n, ast.Call)
        and isinstance(n.func, ast.Attribute)
        and n.func.attr in {"kjor", "testkjor"}
    ]
    assert kall, "fant ingen kjøringer i demoskriptet; er sjekken utdatert?"
    for n in kall:
        formaal = next((k.value for k in n.keywords if k.arg == "formaal"), None)
        assert isinstance(formaal, ast.Constant) and isinstance(formaal.value, str), (
            f"linje {n.lineno}: kjøringen mangler formål som tekst"
        )
        assert formaal.value.startswith("Demo:"), f"linje {n.lineno}: formålet må starte med «Demo:»"
