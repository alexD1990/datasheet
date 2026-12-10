"""Mellomlagring av nøkkelsettet (B3): hentes én gang, fornyes ved ukjent nøkkel og tåler brudd."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from app.palogging import Nokkelsett, UgyldigToken
from tests.conftest import Utsteder

URL = "http://keycloak:8080/realms/datasheet/protocol/openid-connect/certs"


class FalskIdp:
    def __init__(self, utsteder: Utsteder) -> None:
        self.jwks = utsteder.jwks()
        self.kall = 0
        self.nede = False

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.kall += 1
        if self.nede:
            return httpx.Response(503)
        return httpx.Response(200, json=self.jwks)


class Klokke:
    def __init__(self) -> None:
        self.na = 1000.0

    def __call__(self) -> float:
        return self.na


def _nokkelsett(idp: FalskIdp, klokke: Klokke) -> Nokkelsett:
    return Nokkelsett(
        jwks_url=URL,
        levetid_s=3600,
        klient=httpx.Client(transport=httpx.MockTransport(idp.handler)),
        klokke=klokke,
    )


def test_hentes_en_gang_og_mellomlagres(utsteder: Utsteder) -> None:
    idp, klokke = FalskIdp(utsteder), Klokke()
    ns = _nokkelsett(idp, klokke)
    ns.nokkel(utsteder.kid)
    klokke.na += 600
    ns.nokkel(utsteder.kid)
    assert idp.kall == 1


def test_hentes_paa_nytt_naar_levetiden_er_ute(utsteder: Utsteder) -> None:
    idp, klokke = FalskIdp(utsteder), Klokke()
    ns = _nokkelsett(idp, klokke)
    ns.nokkel(utsteder.kid)
    klokke.na += 3601
    ns.nokkel(utsteder.kid)
    assert idp.kall == 2


def test_ukjent_nokkel_gir_ny_henting_men_ikke_storm(utsteder: Utsteder) -> None:
    idp, klokke = FalskIdp(utsteder), Klokke()
    ns = _nokkelsett(idp, klokke)
    ns.nokkel(utsteder.kid)
    klokke.na += 60
    with pytest.raises(UgyldigToken):
        ns.nokkel("ukjent")
    assert idp.kall == 2
    with pytest.raises(UgyldigToken):
        ns.nokkel("ukjent")  # rett etter: ingen ny henting
    assert idp.kall == 2


def test_rotert_nokkel_finnes_etter_ny_henting(utsteder: Utsteder) -> None:
    idp, klokke = FalskIdp(utsteder), Klokke()
    ns = _nokkelsett(idp, klokke)
    ns.nokkel(utsteder.kid)
    ny = Utsteder()
    idp.jwks = {"keys": idp.jwks["keys"] + ny.jwks()["keys"]}
    klokke.na += 60
    assert ns.nokkel(ny.kid).key_id == ny.kid


def test_mellomlagret_nokkelsett_brukes_naar_idp_er_nede(utsteder: Utsteder) -> None:
    idp, klokke = FalskIdp(utsteder), Klokke()
    ns = _nokkelsett(idp, klokke)
    ns.nokkel(utsteder.kid)
    idp.nede = True
    klokke.na += 7200
    assert ns.nokkel(utsteder.kid).key_id == utsteder.kid


def test_idp_nede_fra_start_gir_ugyldig_token(utsteder: Utsteder) -> None:
    idp, klokke = FalskIdp(utsteder), Klokke()
    idp.nede = True
    with pytest.raises(UgyldigToken):
        _nokkelsett(idp, klokke).nokkel(utsteder.kid)


def test_fil_leses_paa_nytt_naar_den_endres(tmp_path: Path, utsteder: Utsteder) -> None:
    import os

    fil = tmp_path / "jwks.json"
    fil.write_text(json.dumps(utsteder.jwks()), encoding="utf-8")
    ns = Nokkelsett(jwks_fil=fil)
    assert ns.nokkel(utsteder.kid).key_id == utsteder.kid

    ny = Utsteder()
    fil.write_text(json.dumps(ny.jwks()), encoding="utf-8")
    st = fil.stat()
    os.utime(fil, (st.st_atime, st.st_mtime + 10))
    assert ns.nokkel(ny.kid).key_id == ny.kid
    with pytest.raises(UgyldigToken):
        ns.nokkel(utsteder.kid)


def test_krever_url_eller_fil() -> None:
    with pytest.raises(ValueError, match="JWKS"):
        Nokkelsett()


def test_treg_idp_holder_ikke_andre_foresporsler_igjen(utsteder: Utsteder) -> None:
    """Når nøkkelsettet fornyes og identitetsleverandøren er treg, svarer andre forespørsler
    med det mellomlagrede nøkkelsettet i stedet for å vente på HTTP-kallet."""
    import threading
    import time as tid

    startet, slipp = threading.Event(), threading.Event()
    idp, klokke = FalskIdp(utsteder), Klokke()
    ns = _nokkelsett(idp, klokke)
    ns.nokkel(utsteder.kid)  # første henting, rask

    opprinnelig = idp.handler

    def treg(request: httpx.Request) -> httpx.Response:
        startet.set()
        slipp.wait(10)
        return opprinnelig(request)

    idp.handler = treg  # type: ignore[method-assign]
    ns._klient = httpx.Client(transport=httpx.MockTransport(lambda r: idp.handler(r)))
    klokke.na += 3601  # nøkkelsettet er utløpt

    henter = threading.Thread(target=ns.nokkel, args=(utsteder.kid,))
    henter.start()
    assert startet.wait(5), "hentingen startet ikke"
    try:
        for_ = tid.monotonic()
        assert ns.nokkel(utsteder.kid).key_id == utsteder.kid
        assert tid.monotonic() - for_ < 1, "forespørselen ventet på den trege hentingen"
    finally:
        slipp.set()
        henter.join(5)
    assert idp.kall == 2


def test_samtidige_foresporsler_uten_nokler_henter_bare_en_gang(utsteder: Utsteder) -> None:
    import threading

    idp, klokke = FalskIdp(utsteder), Klokke()
    ns = _nokkelsett(idp, klokke)
    traader = [threading.Thread(target=ns.nokkel, args=(utsteder.kid,)) for _ in range(8)]
    for t in traader:
        t.start()
    for t in traader:
        t.join(5)
    assert idp.kall == 1
