"""Tester for fase 4a: loggperioder, nøkkelring, kontrollpunkter og sikker sletting (B14, B15, B26, B27)."""

from __future__ import annotations

import json
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime

import pytest
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import DBAPIError

from app import logg, styringslogg
from app.loggperiode import avslutt_perioder, send_kontrollpunkter, slett_utlopte_perioder
from app.nokkelring import Nokkelring, tolk_gamle_nokler, valider_nokkel_id
from app.palogging import Bruker

NOKKEL_1 = b"nokkel-periode-1-minst-trettito-tegn-lang-0001"
NOKKEL_2 = b"nokkel-periode-2-minst-trettito-tegn-lang-0002"
NOKKEL_3 = b"nokkel-periode-3-minst-trettito-tegn-lang-0003"


@pytest.fixture
def metadata_eier(ny_metadatabase: str) -> Iterator[Engine]:
    e = create_engine(ny_metadatabase)
    with e.begin() as conn:
        for tabell in (
            "avvik",
            "kjoring",
            "styringslogg",
            "logg_periode",
            "sporring_versjon",
            "parameter",
            "tilgang",
            "godkjenning",
            "overvaket_nokkel",
        ):
            conn.execute(text(f"ALTER TABLE {tabell} DISABLE TRIGGER USER"))  # noqa: S608
        conn.execute(
            text(
                "TRUNCATE avvik, kjoring, styringslogg, logg_periode, godkjenning, "
                "parameter, tilgang, sporring_versjon, sporring, kobling, overvaket_nokkel "
                "RESTART IDENTITY CASCADE"
            )
        )
        for tabell in (
            "avvik",
            "kjoring",
            "styringslogg",
            "logg_periode",
            "sporring_versjon",
            "parameter",
            "tilgang",
            "godkjenning",
            "overvaket_nokkel",
        ):
            conn.execute(text(f"ALTER TABLE {tabell} ENABLE TRIGGER USER"))  # noqa: S608
    try:
        yield e
    finally:
        e.dispose()


@pytest.fixture
def metadata_api(api_db_url: str) -> Iterator[Engine]:
    e = create_engine(api_db_url)
    try:
        yield e
    finally:
        e.dispose()


def _sett_opp_versjon(engine: Engine) -> int:
    with engine.begin() as conn:
        kobling_id = conn.execute(
            text(
                "INSERT INTO kobling (navn, dialekt, hemmelighet_ref) "
                "VALUES ('test-k', 'postgres', 'DATASHEET_KOBLING_TEST') RETURNING id"
            )
        ).scalar_one()
        sporring_id = conn.execute(
            text(
                "INSERT INTO sporring (navn, beskrivelse, eier) VALUES ('test-s', 'desc', 'eier') RETURNING id"
            )
        ).scalar_one()
        versjon_id = conn.execute(
            text(
                "INSERT INTO sporring_versjon (sporring_id, versjon, sql, kobling_id, status, dataklasse, opprettet_av) "
                "VALUES (:s, 1, 'SELECT 1', :k, 'utkast', 'intern', 'analytiker') RETURNING id"
            ),
            {"s": sporring_id, "k": kobling_id},
        ).scalar_one()
    return int(versjon_id)


def _ny_kjoring(versjon_id: int) -> logg.NyKjoring:
    return logg.NyKjoring(
        kjoring_id=uuid.uuid4(),
        bruker_id="sara-oid",
        bruker="Sara Saksbehandler",
        versjon_id=versjon_id,
        parametre={"fnr": "01819012345"},
        formaal="Sak 123",
        antall_rader=1,
        varighet_ms=12,
        status="ok",
        sql_hash=logg.sha256("SELECT 1"),
    )


def test_tolk_gamle_nokler_json_og_par() -> None:
    fra_json = tolk_gamle_nokler(json.dumps({"k2026-10": NOKKEL_1.decode(), "k2026-11": NOKKEL_2.decode()}))
    assert fra_json == {"k2026-10": NOKKEL_1, "k2026-11": NOKKEL_2}

    fra_par = tolk_gamle_nokler(f"k2026-10={NOKKEL_1.decode()}, k2026-11={NOKKEL_2.decode()}")
    assert fra_par == {"k2026-10": NOKKEL_1, "k2026-11": NOKKEL_2}

    with pytest.raises(ValueError, match="minst 32"):
        tolk_gamle_nokler("k1=for-kort")
    with pytest.raises(ValueError, match="ugyldig nøkkel-ID"):
        valider_nokkel_id("ugyldig id!")


def test_perioder_nokkelbytte_og_kontrollpunkter(
    metadata_eier: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    versjon_id = _sett_opp_versjon(metadata_eier)
    bruker = Bruker(bruker_id="dina-oid", bruker="Dina", grupper=frozenset({"dataansvarlige"}))

    ring_1 = Nokkelring(aktiv_id="k2026-10", aktiv_nokkel=NOKKEL_1, alle={"k2026-10": NOKKEL_1})
    ring_2 = Nokkelring(
        aktiv_id="k2026-11",
        aktiv_nokkel=NOKKEL_2,
        alle={"k2026-10": NOKKEL_1, "k2026-11": NOKKEL_2},
    )

    # Skriv rader i oktober med nøkkel 1.
    logg.skriv(metadata_eier, _ny_kjoring(versjon_id), ring_1, tid=datetime(2026, 10, 5, 10, 0, tzinfo=UTC))
    logg.skriv(metadata_eier, _ny_kjoring(versjon_id), ring_1, tid=datetime(2026, 10, 20, 12, 0, tzinfo=UTC))
    styringslogg.skriv(
        metadata_eier,
        bruker,
        "logg_sok",
        {"side": 1},
        2,
        ring_1,
        tid=datetime(2026, 10, 20, 12, 5, tzinfo=UTC),
    )

    # Ny måned (november) med ny nøkkel: oktober avsluttes automatisk med kontrollpunkt til stdout.
    capsys.readouterr()
    logg.skriv(metadata_eier, _ny_kjoring(versjon_id), ring_2, tid=datetime(2026, 11, 2, 9, 0, tzinfo=UTC))
    styringslogg.skriv(
        metadata_eier, bruker, "logg_sok", {"side": 1}, 3, ring_2, tid=datetime(2026, 11, 2, 9, 5, tzinfo=UTC)
    )
    ut = capsys.readouterr().out
    linjer = [json.loads(linje) for linje in ut.strip().splitlines() if linje.strip()]
    assert len(linjer) == 2
    assert {obj["kjede"] for obj in linjer} == {"kjoring", "styringslogg"}
    for obj in linjer:
        assert obj["type"] == "kontrollpunkt"
        assert obj["periode"] == "2026-10"
        assert obj["status"] == "avsluttet"
        # Ingen personopplysninger i kontrollpunktet.
        assert "Sara" not in json.dumps(obj)
        assert "01819012345" not in json.dumps(obj)

    # Verifisering med full nøkkelring består på tvers av begge periodene.
    vk = logg.verifiser(metadata_eier, ring_2)
    vs = styringslogg.verifiser(metadata_eier, ring_2)
    assert vk.ok and vk.antall == 3 and len(vk.perioder) == 2
    assert vs.ok and vs.antall == 2 and len(vs.perioder) == 2

    # Mangler gammel nøkkel -> verifisering melder feil (B27).
    ring_uten_gammel = Nokkelring(aktiv_id="k2026-11", aktiv_nokkel=NOKKEL_2, alle={"k2026-11": NOKKEL_2})
    vk_feil = logg.verifiser(metadata_eier, ring_uten_gammel)
    assert not vk_feil.ok
    assert any("k2026-10" in f["feil"] for f in vk_feil.feil)


def test_nodrotasjon_og_kontrollpunkt_uten_sletting(
    metadata_eier: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    versjon_id = _sett_opp_versjon(metadata_eier)
    ring_1 = Nokkelring(aktiv_id="k1", aktiv_nokkel=NOKKEL_1, alle={"k1": NOKKEL_1})
    ring_2 = Nokkelring(aktiv_id="k2", aktiv_nokkel=NOKKEL_2, alle={"k1": NOKKEL_1, "k2": NOKKEL_2})

    logg.skriv(metadata_eier, _ny_kjoring(versjon_id), ring_1, tid=datetime(2026, 12, 1, 10, 0, tzinfo=UTC))
    avslutt_perioder(metadata_eier, tidlig=True, na=datetime(2026, 12, 2, 10, 0, tzinfo=UTC))
    logg.skriv(metadata_eier, _ny_kjoring(versjon_id), ring_2, tid=datetime(2026, 12, 2, 11, 0, tzinfo=UTC))

    v = logg.verifiser(metadata_eier, ring_2)
    assert v.ok
    assert [p.periode for p in v.perioder] == ["2026-12", "2026-12-r1"]
    assert [p.nokkel_id for p in v.perioder] == ["k1", "k2"]

    capsys.readouterr()
    punkter = send_kontrollpunkter(metadata_eier, na=datetime(2026, 12, 2, 12, 0, tzinfo=UTC))
    assert len(punkter) == 2
    assert capsys.readouterr().out.strip()


def test_sletting_med_avvikssperre_og_api_kan_ikke_slette(
    metadata_eier: Engine, metadata_api: Engine
) -> None:
    versjon_id = _sett_opp_versjon(metadata_eier)
    bruker = Bruker(bruker_id="dina-oid", bruker="Dina", grupper=frozenset({"dataansvarlige"}))
    ring = Nokkelring(aktiv_id="k1", aktiv_nokkel=NOKKEL_1, alle={"k1": NOKKEL_1})

    k_gammel = logg.skriv(
        metadata_eier, _ny_kjoring(versjon_id), ring, tid=datetime(2026, 1, 10, 10, 0, tzinfo=UTC)
    )
    styringslogg.skriv(
        metadata_eier, bruker, "logg_sok", {"side": 1}, 1, ring, tid=datetime(2026, 1, 10, 10, 5, tzinfo=UTC)
    )
    # Ny periode i desember lukker januar-perioden.
    logg.skriv(metadata_eier, _ny_kjoring(versjon_id), ring, tid=datetime(2026, 12, 1, 10, 0, tzinfo=UTC))
    styringslogg.skriv(
        metadata_eier, bruker, "logg_sok", {"side": 1}, 1, ring, tid=datetime(2026, 12, 1, 10, 5, tzinfo=UTC)
    )

    # Legg inn et ubehandlet avvik på den gamle kjøringen.
    with metadata_eier.begin() as conn:
        avvik_id = conn.execute(
            text(
                "INSERT INTO avvik (kjoring_id, regel, alvorlighet, bruker_id, beskrivelse) "
                "VALUES (:kid, 'overvaket_nokkel', 'hoy', 'sara-oid', 'Testavvik') RETURNING id"
            ),
            {"kid": k_gammel.id},
        ).scalar_one()

    # 1. Uten lagringstid slettes ingenting (B26).
    tom = slett_utlopte_perioder(metadata_eier, None, na=datetime(2026, 12, 15, tzinfo=UTC))
    assert tom.slettet == [] and tom.blokkert == []

    # 2. Med ubehandlet avvik stoppes sletting av kjoring-perioden med tydelig melding.
    res_blokkert = slett_utlopte_perioder(metadata_eier, 6, na=datetime(2026, 12, 15, tzinfo=UTC))
    assert any(
        b.kjede == "kjoring" and b.periode == "2026-01" and "ubehandlede avvik" in b.grunn
        for b in res_blokkert.blokkert
    )
    assert any(s.kjede == "styringslogg" and s.periode == "2026-01" for s in res_blokkert.slettet)

    # 3. Behandle avviket, prøv først at datasheet_api IKKE kan slette.
    with metadata_eier.begin() as conn:
        conn.execute(
            text(
                "UPDATE avvik SET behandlet_av = 'dina-oid', behandlet = now(), behandlet_kommentar = 'OK' "
                "WHERE id = :id"
            ),
            {"id": avvik_id},
        )
    with pytest.raises(DBAPIError):
        slett_utlopte_perioder(metadata_api, 6, na=datetime(2026, 12, 15, tzinfo=UTC))

    # 4. Eieren / vedlikeholdsrollen får slette den avsluttede, utløpte perioden.
    res_ok = slett_utlopte_perioder(metadata_eier, 6, na=datetime(2026, 12, 15, tzinfo=UTC))
    assert len(res_ok.slettet) == 1
    assert res_ok.slettet[0].kjede == "kjoring"
    assert res_ok.slettet[0].periode == "2026-01"
    assert res_ok.slettet[0].antall_rader == 1
    assert res_ok.slettet[0].antall_avvik == 1

    # 5. Resten av kjeden verifiserer fortsatt helt grønt via kontrollpunktet!
    vk = logg.verifiser(metadata_eier, ring)
    vs = styringslogg.verifiser(metadata_eier, ring)
    assert vk.ok and vk.antall == 1
    assert [p.status for p in vk.perioder] == ["slettet", "apen"]
    assert vs.ok and vs.antall == 1
    assert [p.status for p in vs.perioder] == ["slettet", "apen"]

    # 6. Kontrollpunktet i logg_periode kan aldri slettes.
    with pytest.raises(DBAPIError), metadata_eier.begin() as conn:
        conn.execute(text("DELETE FROM logg_periode"))
