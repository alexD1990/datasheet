"""API-bildet installerer fra requirements.lock. Den må ha med alt pyproject.toml krever."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

API = Path(__file__).resolve().parents[1]


def _navn(krav: str) -> str:
    return re.split(r"[\[<>=!~; ]", krav, maxsplit=1)[0].lower().replace("_", "-")


def test_laasfilen_har_alle_avhengigheter() -> None:
    prosjekt = tomllib.loads((API / "pyproject.toml").read_text())["project"]
    krav = [*prosjekt["dependencies"], *prosjekt["optional-dependencies"]["databricks"]]
    laast = {
        m.group(1).lower().replace("_", "-")
        for m in re.finditer(r"^([A-Za-z0-9_.\-]+)==", (API / "requirements.lock").read_text(), re.M)
    }
    mangler = sorted({_navn(k) for k in krav} - laast)
    assert mangler == [], f"kjør uv export (se toppen av requirements.lock); mangler {mangler}"
