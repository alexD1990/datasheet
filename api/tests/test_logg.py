"""Revisjonsloggen: hash-kjede, skriving etter tur og verifisering som finner manipulering."""

from __future__ import annotations

import threading
import uuid
from collections.abc import Iterator
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import Engine, create_engine, text

from app import logg
from tests.conftest import migrer_paa_nytt
from tests.test_migreringer import _versjon


@pytest.fixture
def eier(metadata_url: str) -> Iterator[Engine]:
    """Tom metadatabase for hver test, så kjeden starter på nytt."""
    migrer_paa_nytt(metadata_url)
    e = create_engine(metadata_url)
    yield e
    e.dispose()


@pytest.fixture
def api(api_db_url: str, eier: Engine) -> Iterator[Engine]:
    e = create_engine(api_db_url, pool_size=20)
    yield e
    e.dispose()


@pytest.fixture
def versjon(eier: Engine) -> int:
    with eier.begin() as conn:
        return _versjon(conn, "publisert")


def _ny(versjon: int, **felt: object) -> logg.NyKjoring:
    standard: dict[str, object] = {
        "kjoring_id": uuid.uuid4(),
        "bruker_id": "8b580b3e-0000-4000-8000-000000000001",
        "bruker": "saksbehandler",
        "versjon_id": versjon,
        "parametre": {
            "nokler": ["22819646523"],
            "aar": 2025,
            "fra": date(2025, 1, 1),
            "belop": Decimal("1.50"),
        },
        "formaal": "sak 2026/123 – kontroll",
        "antall_rader": 1,
        "varighet_ms": 12,
        "status": "ok",
        "sql_hash": logg.sha256("SELECT 1"),
    }
    standard.update(felt)
    return logg.NyKjoring(**standard)  # type: ignore[arg-type]


def test_kjeden_starter_med_nullhash_og_lenkes(api: Engine, versjon: int) -> None:
    a = logg.skriv(api, _ny(versjon))
    b = logg.skriv(api, _ny(versjon, status="avvist", antall_rader=None))
    with api.connect() as conn:
        rader = conn.execute(text("SELECT forrige_hash, hash FROM kjoring ORDER BY id")).all()
    assert rader[0] == (logg.NULLHASH, a.hash)
    assert rader[1] == (a.hash, b.hash)
    v = logg.verifiser(api)
    assert (v.ok, v.antall, v.siste_hash) == (True, 2, b.hash)


def test_tom_logg_er_gyldig(api: Engine) -> None:
    assert logg.verifiser(api) == logg.Verifisering(ok=True, antall=0, siste_hash=logg.NULLHASH)


def test_parametre_lagres_som_tekst(api: Engine, versjon: int) -> None:
    logg.skriv(api, _ny(versjon))
    with api.connect() as conn:
        parametre = conn.execute(text("SELECT parametre FROM kjoring")).scalar_one()
    assert parametre == {"nokler": ["22819646523"], "aar": "2025", "fra": "2025-01-01", "belop": "1.50"}


def test_hashen_dekker_alle_felt_i_utvalget(api: Engine, versjon: int) -> None:
    lagret = logg.skriv(api, _ny(versjon))
    with api.connect() as conn:
        rad = dict(conn.execute(text("SELECT * FROM kjoring")).mappings().one())
    assert logg.beregn_hash(rad) == lagret.hash
    for felt, ny_verdi in [
        ("kjoring_id", uuid.uuid4()),
        ("tid", rad["tid"].replace(microsecond=(rad["tid"].microsecond + 1) % 1_000_000)),
        ("bruker_id", "annen"),
        ("bruker", "annen"),
        ("versjon_id", rad["versjon_id"] + 1),
        ("parametre", {"nokler": ["22819646524"]}),
        ("formaal", "annet"),
        ("antall_rader", 2),
        ("varighet_ms", 13),
        ("status", "feil"),
        ("sql_hash", logg.sha256("SELECT 2")),
        ("forrige_hash", "1" * 64),
        ("grunn", "lagt til i ettertid"),
    ]:
        assert logg.beregn_hash({**rad, felt: ny_verdi}) != lagret.hash, felt


def test_grunn_lagres_og_dekkes_av_hashen(eier: Engine, api: Engine, versjon: int) -> None:
    lagret = logg.skriv(api, _ny(versjon, status="avvist", antall_rader=None, grunn="Formål\x00 mangler"))
    with api.connect() as conn:
        rad = dict(conn.execute(text("SELECT * FROM kjoring")).mappings().one())
    assert rad["grunn"] == "Formål\ufffd mangler"
    assert logg.beregn_hash(rad) == lagret.hash
    assert logg.beregn_hash({**rad, "grunn": "noe annet"}) != lagret.hash
    _som_eier_uten_triggere(eier, "UPDATE kjoring SET grunn = NULL WHERE id = :i", {"i": lagret.id})
    assert not logg.verifiser(api).ok


def test_samtidige_skrivinger_gir_hel_kjede(api: Engine, versjon: int) -> None:
    """Flere API-kopier skriver samtidig: advisory lock gjør at de skriver etter tur."""
    feil: list[BaseException] = []
    start = threading.Barrier(16)

    def skriv() -> None:
        try:
            start.wait()
            for _ in range(5):
                logg.skriv(api, _ny(versjon))
        except BaseException as e:  # noqa: BLE001
            feil.append(e)

    traader = [threading.Thread(target=skriv) for _ in range(16)]
    for t in traader:
        t.start()
    for t in traader:
        t.join(30)
    assert feil == []
    v = logg.verifiser(api)
    assert (v.ok, v.antall) == (True, 80), v.feil


# --- manipulering som eier med triggerne slått av ---


@pytest.fixture
def kjede(api: Engine, versjon: int) -> list[logg.LagretKjoring]:
    return [logg.skriv(api, _ny(versjon, antall_rader=i)) for i in range(5)]


def _som_eier_uten_triggere(eier: Engine, sql: str, params: dict | None = None) -> None:
    with eier.begin() as conn:
        conn.execute(text("ALTER TABLE kjoring DISABLE TRIGGER USER"))
        conn.execute(text(sql), params or {})
        conn.execute(text("ALTER TABLE kjoring ENABLE TRIGGER USER"))


def test_endret_rad_oppdages(eier: Engine, api: Engine, kjede: list[logg.LagretKjoring]) -> None:
    _som_eier_uten_triggere(eier, "UPDATE kjoring SET antall_rader = 999 WHERE id = :i", {"i": kjede[2].id})
    v = logg.verifiser(api)
    assert not v.ok
    assert [(f["id"], f["feil"][:16]) for f in v.feil] == [(kjede[2].id, "innholdet er end")]


def test_endret_parameter_oppdages(eier: Engine, api: Engine, kjede: list[logg.LagretKjoring]) -> None:
    _som_eier_uten_triggere(
        eier,
        "UPDATE kjoring SET parametre = jsonb_set(parametre, '{nokler,0}', '\"01010112345\"') WHERE id = :i",
        {"i": kjede[1].id},
    )
    assert [f["id"] for f in logg.verifiser(api).feil] == [kjede[1].id]


def test_slettet_rad_oppdages(eier: Engine, api: Engine, kjede: list[logg.LagretKjoring]) -> None:
    _som_eier_uten_triggere(eier, "DELETE FROM kjoring WHERE id = :i", {"i": kjede[2].id})
    v = logg.verifiser(api)
    assert not v.ok
    assert [(f["id"], f["feil"][:5]) for f in v.feil] == [(kjede[3].id, "brudd")]
    assert v.antall == 4


def test_innsatt_rad_oppdages(
    eier: Engine, api: Engine, versjon: int, kjede: list[logg.LagretKjoring]
) -> None:
    # Lag et hull i id-ene, og sett inn en falsk rad der, med kopiert innhold.
    with eier.begin() as conn:
        conn.execute(text("ALTER TABLE kjoring ALTER COLUMN id RESTART WITH 100"))
    etter = logg.skriv(api, _ny(versjon))
    _som_eier_uten_triggere(
        eier,
        "INSERT INTO kjoring (id, kjoring_id, tid, bruker_id, bruker, versjon_id, parametre, formaal, antall_rader, "
        "varighet_ms, status, sql_hash, forrige_hash, hash) OVERRIDING SYSTEM VALUE "
        "SELECT 50, gen_random_uuid(), tid, bruker_id, bruker, versjon_id, parametre, formaal, antall_rader, "
        "varighet_ms, status, sql_hash, :f, :h FROM kjoring WHERE id = :i",
        {"i": kjede[0].id, "f": "a" * 64, "h": "b" * 64},
    )
    v = logg.verifiser(api)
    assert not v.ok
    assert {f["id"] for f in v.feil} == {50, etter.id}


def test_byttet_rekkefolge_oppdages(eier: Engine, api: Engine, kjede: list[logg.LagretKjoring]) -> None:
    _som_eier_uten_triggere(
        eier,
        "UPDATE kjoring SET id = CASE id WHEN :a THEN -1 ELSE id END WHERE id = :a",
        {"a": kjede[1].id},
    )
    _som_eier_uten_triggere(
        eier, "UPDATE kjoring SET id = :a WHERE id = :b", {"a": kjede[1].id, "b": kjede[2].id}
    )
    _som_eier_uten_triggere(eier, "UPDATE kjoring SET id = :b WHERE id = -1", {"b": kjede[2].id})
    assert not logg.verifiser(api).ok


def test_til_loggverdi() -> None:
    assert logg.til_loggverdi([1, 2.5, None, True, date(2025, 1, 2)]) == [
        "1",
        "2.5",
        None,
        "true",
        "2025-01-02",
    ]
    with pytest.raises(TypeError):
        logg.til_loggverdi(object())
