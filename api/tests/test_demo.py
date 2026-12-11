"""Demoskriptet: alle kjøringer det lager, skal kunne kjennes igjen i loggen på «Demo:» i formålet.

Sjekken leser skriptet statisk (uten database), så den går også uten Postgres.
"""

from __future__ import annotations

import ast
import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

from app.sqlkontroll import kontroller

SKRIPT = Path(__file__).resolve().parents[2] / "demo" / "sporringer" / "lag_demosporringer.py"


def _skript() -> ModuleType:
    spec = importlib.util.spec_from_file_location("lag_demosporringer", SKRIPT)
    assert spec is not None and spec.loader is not None
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def test_demoen_kan_prove_tillegget_uten_terminalen() -> None:
    """Spørringene som trengs for å prøve tillegget i Excel: personer med fnr og en orgnr-berikelse."""
    sporringer = {s["navn"]: s for s in _skript().SPORRINGER}
    assert len(sporringer) == 5  # katalogen til saksbehandler (røyktesten teller den også)

    personer = sporringer["Personer på et poststed"]
    assert personer["dataklasse"] == "personopplysninger"
    assert personer["krever_formaal"] is True
    assert personer["inn_nokkeltype"] is None
    assert [(p.navn, p.pakrevd) for p in personer["parametere"]] == [
        ("poststed", True),
        ("fodt_etter", False),
    ]
    assert personer["sql"].lstrip().upper().startswith("SELECT P.FNR")

    virksomhet = sporringer["Virksomhet fra organisasjonsnummer"]
    assert virksomhet["inn_nokkeltype"] == "orgnr"
    assert "poststed" in virksomhet["sql"]
    assert "ORDER BY" not in virksomhet["sql"].upper()  # orgnr er unikt, så én rad per nøkkel


def test_utkastet_og_versjonen_til_godkjenning_har_egne_navn() -> None:
    skript = _skript()
    publiserte = {s["navn"] for s in skript.SPORRINGER}
    assert skript.UTKAST["navn"] not in publiserte
    assert skript.TIL_GODKJENNING["navn"] not in publiserte


def test_saksbehandlergruppen_er_saksbehandlere_uten_oppsett(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATASHEET_DEMO_SAKSBEHANDLER_GRUPPE", raising=False)
    monkeypatch.delenv("DATASHEET_DEMO_SAKSBEHANDLER_GRUPPE_NAVN", raising=False)
    assert _skript().saksbehandlergruppe() == ("saksbehandlere", "", "Saksbehandlere")


def test_saksbehandlergruppen_kan_settes_fra_miljoet(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATASHEET_DEMO_SAKSBEHANDLER_GRUPPE", "11111111-2222-3333-4444-555555555555")
    monkeypatch.setenv("DATASHEET_DEMO_SAKSBEHANDLER_GRUPPE_NAVN", "Saksbehandlere (Entra)")
    assert _skript().saksbehandlergruppe() == (
        "11111111-2222-3333-4444-555555555555",
        "Saksbehandlere (Entra)",
        "Saksbehandlere (Entra)",
    )


def test_tom_gruppe_i_miljoet_gir_standarden(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATASHEET_DEMO_SAKSBEHANDLER_GRUPPE", "  ")
    monkeypatch.delenv("DATASHEET_DEMO_SAKSBEHANDLER_GRUPPE_NAVN", raising=False)
    assert _skript().saksbehandlergruppe()[0] == "saksbehandlere"


def test_all_sql_i_demoskriptet_bestaar_kontrollen() -> None:
    skript = _skript()
    for s in [*skript.SPORRINGER, skript.UTKAST, skript.TIL_GODKJENNING]:
        erklaerte = [p.navn for p in s["parametere"]]
        kontroller(s["sql"], "postgres", erklaerte, berikelse=s["inn_nokkeltype"] is not None)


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
