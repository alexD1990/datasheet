"""Kjøring gjennom API-et: katalog, /kjor, /berik og verifisering av loggen.

Testene kjører mot demo-varehuset med API-ets egen databasebruker for metadatabasen, slik som i
drift. Sikkerhetsreglene har egne tester: injeksjon, manglende tilgang, manglende formål, dataklasse
som ikke er godkjent, `:bruker` som ikke kan settes, og at hvert forsøk logges.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, text

from app import katalog, logg
from app.katalog import ParameterDef
from app.main import lag_app
from tests.conftest import Utsteder, lag_innstillinger, migrer_paa_nytt

ANALYTIKER = "id-analytiker"
DATAANSVARLIG = "id-dataansvarlig"
SAKSBEHANDLER_ID = "1b2c3d4e"  # `sub` i testtokenet
KOBLING_REF = "DATASHEET_KOBLING_TESTVAREHUS"
BRUTT_REF = "DATASHEET_KOBLING_BRUTT"
BRUTT_DATABRICKS_REF = "DATASHEET_KOBLING_BRUTT_DATABRICKS"
HEMMELIG_TOKEN = "dapiabcdef0123456789abcdef01234567"


@pytest.fixture(scope="module")
def eier(metadata_url: str) -> Iterator[Engine]:
    migrer_paa_nytt(metadata_url)
    e = create_engine(metadata_url)
    yield e
    e.dispose()


@pytest.fixture(scope="module")
def sporringer(eier: Engine, varehus_url: str) -> Iterator[dict[str, int]]:
    """Publiserte testspørringer. Nøklene er navn brukt i testene."""
    gammel = {r: os.environ.get(r) for r in (KOBLING_REF, BRUTT_REF, BRUTT_DATABRICKS_REF)}
    os.environ[KOBLING_REF] = varehus_url
    os.environ[BRUTT_REF] = f"postgresql+psycopg://datasheet_leser:{HEMMELIG_TOKEN}@127.0.0.1:1/varehus"
    os.environ[BRUTT_DATABRICKS_REF] = f"databricks://token:{HEMMELIG_TOKEN}@vert:ikkeport?http_path=/x"
    ider: dict[str, int] = {}
    klasser = ("intern", "personopplysninger", "sensitiv")

    def lag(
        navn: str,
        sql: str,
        *,
        parametere: tuple[ParameterDef, ...] = (),
        nokkeltype: str | None = None,
        dataklasse: str = "intern",
        grupper: tuple[str, ...] = ("saksbehandlere",),
        krever_formaal: bool = True,
        maks_rader: int = 1000,
        publiser: bool = True,
        kobling_id: int | None = None,
    ) -> None:
        s = katalog.opprett_sporring(conn, navn, ANALYTIKER)
        v = katalog.opprett_utkast(
            conn,
            sporring_id=s,
            sql=sql,
            kobling_id=kobling_id or kobling,
            dataklasse=dataklasse,
            opprettet_av=ANALYTIKER,
            parametere=parametere,
            inn_nokkeltype=nokkeltype,
        )
        if publiser:
            katalog.send_til_godkjenning(conn, v)
            katalog.publiser(conn, v, godkjent_av=DATAANSVARLIG, tillatte_dataklasser=klasser)
        for g in grupper:
            katalog.gi_tilgang(conn, s, g, krever_formaal=krever_formaal, maks_rader=maks_rader)
        ider[navn] = s

    with eier.begin() as conn:
        kobling = katalog.opprett_kobling(conn, "testvarehus", "postgres", KOBLING_REF)
        lag(
            "virksomheter",
            "SELECT orgnr, navn, orgform, stiftet FROM datasheet.virksomhet "
            "WHERE stiftet BETWEEN :fra AND :til AND (CAST(:orgform AS text) IS NULL OR orgform = :orgform) "
            "ORDER BY orgnr",
            parametere=(
                ParameterDef("fra", "dato"),
                ParameterDef("til", "dato"),
                ParameterDef("orgform", "tekst", pakrevd=False),
            ),
        )
        lag(
            "personer",
            "SELECT fnr AS nokkel, fornavn, etternavn, fodselsdato FROM datasheet.person WHERE fnr = ANY(:nokler)",
            nokkeltype="fnr",
            dataklasse="personopplysninger",
            krever_formaal=True,
        )
        lag("mange", "SELECT fnr FROM datasheet.person ORDER BY fnr", maks_rader=10, krever_formaal=False)
        lag("hvem", "SELECT :bruker AS bruker_id", krever_formaal=False)
        lag("sensitiv", "SELECT 1 AS x", dataklasse="sensitiv", krever_formaal=False)
        lag("andres", "SELECT 1 AS x", grupper=("analytikere",), krever_formaal=False)
        lag("upublisert", "SELECT 1 AS x", publiser=False, krever_formaal=False)
        lag("treg", "SELECT count(*) AS n FROM generate_series(1, 500000000)", krever_formaal=False)
        # Koblinger med en hemmelighet som ikke skal lekke: én som ikke svarer, én som ikke kan tolkes.
        for navn, dialekt, ref in (
            ("brutt", "postgres", BRUTT_REF),
            ("brutt_databricks", "databricks", BRUTT_DATABRICKS_REF),
        ):
            lag(
                navn,
                "SELECT 1 AS x",
                krever_formaal=False,
                kobling_id=katalog.opprett_kobling(conn, navn, dialekt, ref),
            )
        # To grupper med ulik tilgang (B16).
        lag(
            "to_grupper",
            "SELECT generate_series(1, 10) AS x",
            grupper=("saksbehandlere",),
            krever_formaal=False,
            maks_rader=2,
        )
        katalog.gi_tilgang(conn, ider["to_grupper"], "kontroll", krever_formaal=True, maks_rader=5)
        lag(
            "en_person",
            "SELECT fnr, etternavn FROM datasheet.person WHERE fnr = :fnr",
            parametere=(ParameterDef("fnr", "fnr"),),
            krever_formaal=False,
        )
    yield ider
    for ref, verdi in gammel.items():
        if verdi is None:
            os.environ.pop(ref, None)
        else:
            os.environ[ref] = verdi


def _app(api_db_url: str, jwks_fil: Path, **overstyr: Any) -> TestClient:
    i = lag_innstillinger(api_db_url, jwks_fil).model_copy(
        update={
            "tillatte_dataklasser": "intern,personopplysninger",
            "styring_grupper": "dataansvarlige",
            "tidsavbrudd_s": 0.5,
            "maks_nokler": 50,
            **overstyr,
        }
    )
    return TestClient(lag_app(i))


@pytest.fixture
def api(api_db_url: str, jwks_fil: Path, sporringer: dict[str, int]) -> Iterator[TestClient]:
    with _app(api_db_url, jwks_fil) as k:
        yield k


def _hode(utsteder: Utsteder, **krav: Any) -> dict[str, str]:
    return {"Authorization": f"Bearer {utsteder.token(**krav)}"}


@pytest.fixture
def sb(utsteder: Utsteder) -> dict[str, str]:
    return _hode(utsteder)


def _siste_logg(eier: Engine) -> dict[str, Any]:
    with eier.connect() as conn:
        return dict(conn.execute(text("SELECT * FROM kjoring ORDER BY id DESC LIMIT 1")).mappings().one())


def _person_fnr(varehus_url: str, n: int) -> list[str]:
    e = create_engine(varehus_url)
    try:
        with e.connect() as conn:
            return [
                r[0]
                for r in conn.execute(
                    text("SELECT fnr FROM datasheet.person ORDER BY fnr LIMIT :n"), {"n": n}
                )
            ]
    finally:
        e.dispose()


# --- katalog ---


def test_katalog_viser_det_brukeren_har_tilgang_til(
    api: TestClient, sb: dict[str, str], sporringer: dict[str, int]
) -> None:
    r = api.get("/api/v1/katalog", headers=sb)
    assert r.status_code == 200
    navn = {o["navn"] for o in r.json()}
    assert {"virksomheter", "personer", "mange", "hvem"} <= navn
    assert not navn & {"sensitiv", "andres", "upublisert"}
    v = next(o for o in r.json() if o["navn"] == "virksomheter")
    assert v["parametere"][2] == {
        "navn": "orgform",
        "type": "tekst",
        "pakrevd": False,
        "er_liste": False,
        "beskrivelse": "",
    }
    assert v["krever_formaal"] is True


def test_katalog_filtrert_paa_nokkeltype(api: TestClient, sb: dict[str, str]) -> None:
    assert [o["navn"] for o in api.get("/api/v1/katalog?nokkeltype=fnr", headers=sb).json()] == ["personer"]
    assert api.get("/api/v1/katalog?nokkeltype=orgnr", headers=sb).json() == []
    assert api.get("/api/v1/katalog?nokkeltype=personnr", headers=sb).status_code == 400


def test_katalog_krever_token(api: TestClient) -> None:
    assert api.get("/api/v1/katalog").status_code == 401
    assert api.get("/api/v1/katalog/1").status_code == 401


def test_en_katalogoppforing_med_parameterskjema(
    api: TestClient, sb: dict[str, str], utsteder: Utsteder, sporringer: dict[str, int]
) -> None:
    r = api.get(f"/api/v1/katalog/{sporringer['virksomheter']}", headers=sb)
    assert r.status_code == 200
    alle = {o["id"]: o for o in api.get("/api/v1/katalog", headers=sb).json()}
    assert r.json() == alle[sporringer["virksomheter"]]
    assert [p["navn"] for p in r.json()["parametere"]] == ["fra", "til", "orgform"]


@pytest.mark.parametrize("navn", ["andres", "upublisert", "sensitiv"])
def test_katalogoppforing_som_ikke_kan_ses_gir_404(
    api: TestClient, sb: dict[str, str], sporringer: dict[str, int], navn: str
) -> None:
    """Uten tilgang, ikke publisert eller dataklasse som ikke er godkjent: samme svar som en ID som
    ikke finnes, så ID-er ikke avslører noe."""
    r = api.get(f"/api/v1/katalog/{sporringer[navn]}", headers=sb)
    ukjent = api.get("/api/v1/katalog/999999", headers=sb)
    assert (r.status_code, r.json()) == (404, ukjent.json())


# --- kjøring ---


def test_kjor_med_parameterskjema(
    api: TestClient, sb: dict[str, str], sporringer: dict[str, int], eier: Engine
) -> None:
    r = api.post(
        f"/api/v1/kjor/{sporringer['virksomheter']}",
        headers=sb,
        json={
            "parametre": {"fra": "01.01.2000", "til": "2025-12-31", "orgform": "SA"},
            "formaal": "Sak 2026/1",
        },
    )
    assert r.status_code == 200, r.text
    svar = r.json()
    assert svar["kolonner"] == ["orgnr", "navn", "orgform", "stiftet"]
    # Typene sier fra til klienten at `stiftet` er en dato (ekte datoer i Excel), ikke tekst.
    assert svar["kolonnetyper"] == ["tekst", "tekst", "tekst", "dato"]
    assert svar["avkortet"] is False
    assert svar["antall_rader"] == len(svar["rader"]) > 0
    assert all(rad[2] == "SA" for rad in svar["rader"])
    assert "ugyldige_nokler" not in svar or svar["ugyldige_nokler"] is None

    rad = _siste_logg(eier)
    assert str(rad["kjoring_id"]) == svar["kjoring_id"]
    assert (rad["status"], rad["bruker_id"], rad["bruker"], rad["formaal"]) == (
        "ok",
        SAKSBEHANDLER_ID,
        "saksbehandler",
        "Sak 2026/1",
    )
    assert rad["parametre"] == {"fra": "2000-01-01", "til": "2025-12-31", "orgform": "SA"}
    assert rad["antall_rader"] == svar["antall_rader"]
    assert rad["sql_hash"] != logg.NULLHASH
    # Resultatdata lagres aldri: ingen orgnr fra svaret finnes i loggraden.
    assert not any(str(r[0]) in str(rad) for r in svar["rader"])


def test_valgfri_parameter_kan_utelates(
    api: TestClient, sb: dict[str, str], sporringer: dict[str, int]
) -> None:
    r = api.post(
        f"/api/v1/kjor/{sporringer['virksomheter']}",
        headers=sb,
        json={"parametre": {"fra": "2000-01-01", "til": "2025-12-31"}, "formaal": "Sak 2026/1"},
    )
    assert r.status_code == 200
    assert {rad[2] for rad in r.json()["rader"]} > {"SA"}


def test_avkortet_ved_radgrensen(api: TestClient, sb: dict[str, str], sporringer: dict[str, int]) -> None:
    svar = api.post(f"/api/v1/kjor/{sporringer['mange']}", headers=sb, json={}).json()
    assert (svar["antall_rader"], svar["avkortet"]) == (10, True)


def test_bruker_fylles_av_api_et(
    api: TestClient, utsteder: Utsteder, sporringer: dict[str, int], eier: Engine
) -> None:
    r = api.post(f"/api/v1/kjor/{sporringer['hvem']}", headers=_hode(utsteder, sub="annen-id"), json={})
    assert r.json()["rader"] == [["annen-id"]]
    assert "bruker" not in _siste_logg(eier)["parametre"]


@pytest.mark.parametrize("navn", ["bruker", "nokler"])
def test_reserverte_parametere_kan_ikke_settes_av_klienten(
    api: TestClient, sb: dict[str, str], sporringer: dict[str, int], eier: Engine, navn: str
) -> None:
    r = api.post(f"/api/v1/kjor/{sporringer['hvem']}", headers=sb, json={"parametre": {navn: "noen-andre"}})
    assert r.status_code == 400
    assert "kan ikke settes av klienten" in r.json()["detail"]
    assert _siste_logg(eier)["status"] == "avvist"


def test_sql_injeksjon_i_parameter_er_bare_data(
    api: TestClient, sb: dict[str, str], sporringer: dict[str, int]
) -> None:
    for verdi in ["SA' OR '1'='1", "SA'; DROP TABLE datasheet.virksomhet; --", "SA\\'"]:
        r = api.post(
            f"/api/v1/kjor/{sporringer['virksomheter']}",
            headers=sb,
            json={
                "parametre": {"fra": "1900-01-01", "til": "2100-01-01", "orgform": verdi},
                "formaal": "test",
            },
        )
        assert r.status_code == 200
        assert r.json()["rader"] == []
    # Tabellen finnes fortsatt.
    r = api.post(
        f"/api/v1/kjor/{sporringer['virksomheter']}",
        headers=sb,
        json={"parametre": {"fra": "1900-01-01", "til": "2100-01-01"}, "formaal": "test"},
    )
    assert r.json()["antall_rader"] > 100


@pytest.mark.parametrize(
    ("parametre", "melding"),
    [
        ({"til": "2025-01-01"}, "fra må fylles ut"),
        ({"fra": "i går", "til": "2025-01-01"}, "fra må være en dato"),
        ({"fra": "2025-01-01", "til": "2025-01-01", "ukjent": 1}, "ukjente parametere: ukjent"),
        ({"fra": "2025-01-01", "til": ["2025-01-01"]}, "til må være én verdi"),
        ({"fra": "2025-01-01", "til": "2025-01-01", "orgform": "x" * 1001}, "lengre enn"),
        ({"fra": "2025-01-01", "til": "2025-01-01", "orgform": "a\x00b"}, "kontrolltegn"),
    ],
)
def test_ugyldige_parametere_avvises(
    api: TestClient,
    sb: dict[str, str],
    sporringer: dict[str, int],
    eier: Engine,
    parametre: dict,
    melding: str,
) -> None:
    r = api.post(
        f"/api/v1/kjor/{sporringer['virksomheter']}",
        headers=sb,
        json={"parametre": parametre, "formaal": "x"},
    )
    assert r.status_code == 400
    assert melding in r.json()["detail"]
    assert str(_siste_logg(eier)["kjoring_id"]) == r.json()["kjoring_id"]


# --- tilgang ---


def test_uten_tilgang_avvises_og_logges(
    api: TestClient, sb: dict[str, str], sporringer: dict[str, int], eier: Engine
) -> None:
    r = api.post(f"/api/v1/kjor/{sporringer['andres']}", headers=sb, json={})
    assert r.status_code == 403
    assert r.json()["detail"] == "Du har ikke tilgang til denne spørringen"
    rad = _siste_logg(eier)
    assert (rad["status"], rad["antall_rader"], str(rad["kjoring_id"])) == (
        "avvist",
        None,
        r.json()["kjoring_id"],
    )


def test_analytiker_uten_tilgang_avvises(
    api: TestClient, utsteder: Utsteder, sporringer: dict[str, int]
) -> None:
    hode = _hode(utsteder, preferred_username="analytiker", sub="id-a", groups=["analytikere"])
    assert api.post(f"/api/v1/kjor/{sporringer['mange']}", headers=hode, json={}).status_code == 403
    assert api.post(f"/api/v1/kjor/{sporringer['andres']}", headers=hode, json={}).status_code == 200


def test_uten_grupper_avvises(api: TestClient, utsteder: Utsteder, sporringer: dict[str, int]) -> None:
    r = api.post(f"/api/v1/kjor/{sporringer['mange']}", headers=_hode(utsteder, groups=None), json={})
    assert r.status_code == 403


def test_dataklasse_som_ikke_er_godkjent_avvises(
    api: TestClient, sb: dict[str, str], sporringer: dict[str, int], eier: Engine
) -> None:
    """B12: dataklassen ble godkjent da spørringen ble publisert, men er tatt ut av oppsettet siden."""
    r = api.post(f"/api/v1/kjor/{sporringer['sensitiv']}", headers=sb, json={})
    assert r.status_code == 403
    assert "Dataklassen «sensitiv»" in r.json()["detail"]
    assert _siste_logg(eier)["status"] == "avvist"


def test_mangler_formaal_avvises(
    api: TestClient, sb: dict[str, str], sporringer: dict[str, int], eier: Engine
) -> None:
    for formaal in [None, "", "   "]:
        r = api.post(
            f"/api/v1/kjor/{sporringer['virksomheter']}",
            headers=sb,
            json={"parametre": {"fra": "2000-01-01", "til": "2025-01-01"}, "formaal": formaal},
        )
        assert r.status_code == 400
        assert r.json()["detail"] == "Formål eller saksnummer må fylles ut"
        assert _siste_logg(eier)["status"] == "avvist"


def test_upublisert_eller_ukjent_gir_404_uten_logg(
    api: TestClient, sb: dict[str, str], sporringer: dict[str, int], eier: Engine
) -> None:
    antall_for = _antall_logg(eier)
    for s in (sporringer["upublisert"], 999999):
        r = api.post(f"/api/v1/kjor/{s}", headers=sb, json={})
        assert r.status_code == 404
        assert "kjoring_id" not in r.json()
    assert _antall_logg(eier) == antall_for


def _antall_logg(eier: Engine) -> int:
    with eier.connect() as conn:
        return conn.execute(text("SELECT count(*) FROM kjoring")).scalar_one()


def test_feil_endepunkt_for_typen_avvises(
    api: TestClient, sb: dict[str, str], sporringer: dict[str, int]
) -> None:
    r = api.post(f"/api/v1/kjor/{sporringer['personer']}", headers=sb, json={"formaal": "x"})
    assert (r.status_code, r.json()["detail"]) == (400, "Spørringen er en berikelse; bruk /berik")
    r = api.post(f"/api/v1/berik/{sporringer['mange']}", headers=sb, json={"nokler": []})
    assert (r.status_code, r.json()["detail"]) == (400, "Spørringen er ikke en berikelse; bruk /kjor")


def test_grense_for_kjoringer_per_time(
    api_db_url: str, jwks_fil: Path, utsteder: Utsteder, sporringer: dict[str, int], eier: Engine
) -> None:
    hode = _hode(utsteder, sub="id-grense")
    with _app(api_db_url, jwks_fil, maks_kjoringer_per_time=3) as k:
        koder = [
            k.post(f"/api/v1/kjor/{sporringer['hvem']}", headers=hode, json={}).status_code for _ in range(5)
        ]
    assert koder == [200, 200, 200, 429, 429]
    rad = _siste_logg(eier)
    assert (rad["status"], rad["grunn"]) == ("avvist", "Du har nådd grensen på 3 kjøringer i timen")


def test_flere_grupper_hoyeste_radgrense_og_formaal_hvis_en_krever_det(
    api: TestClient, utsteder: Utsteder, sporringer: dict[str, int]
) -> None:
    url = f"/api/v1/kjor/{sporringer['to_grupper']}"
    begge = _hode(utsteder, groups=["saksbehandlere", "kontroll"])
    r = api.post(url, headers=begge, json={})
    assert (r.status_code, r.json()["detail"]) == (400, "Formål eller saksnummer må fylles ut")
    r = api.post(url, headers=begge, json={"formaal": "sak 1"})
    assert (r.status_code, r.json()["antall_rader"], r.json()["avkortet"]) == (200, 5, True)

    # Bare gruppen uten formålskrav: lavere radgrense, formål kreves ikke.
    r = api.post(url, headers=_hode(utsteder, groups=["saksbehandlere"]), json={})
    assert (r.status_code, r.json()["antall_rader"]) == (200, 2)


def test_avviste_forsok_teller_ikke_mot_grensen_for_kjoringer(
    api_db_url: str, jwks_fil: Path, utsteder: Utsteder, sporringer: dict[str, int]
) -> None:
    hode = _hode(utsteder, sub="id-avviste-teller-ikke")
    with _app(api_db_url, jwks_fil, maks_kjoringer_per_time=2) as k:
        for _ in range(4):
            assert k.post(f"/api/v1/kjor/{sporringer['andres']}", headers=hode, json={}).status_code == 403
        koder = [
            k.post(f"/api/v1/kjor/{sporringer['hvem']}", headers=hode, json={}).status_code for _ in range(3)
        ]
    assert koder == [200, 200, 429]


def test_feil_og_tidsavbrudd_teller_mot_grensen(
    api_db_url: str, jwks_fil: Path, utsteder: Utsteder, sporringer: dict[str, int]
) -> None:
    hode = _hode(utsteder, sub="id-tidsavbrudd-teller")
    with _app(api_db_url, jwks_fil, maks_kjoringer_per_time=1) as k:
        assert k.post(f"/api/v1/kjor/{sporringer['treg']}", headers=hode, json={}).status_code == 504
        assert k.post(f"/api/v1/kjor/{sporringer['hvem']}", headers=hode, json={}).status_code == 429


def test_grense_for_avviste_forsok(
    api_db_url: str, jwks_fil: Path, utsteder: Utsteder, sporringer: dict[str, int], eier: Engine
) -> None:
    hode = _hode(utsteder, sub="id-avviste")
    with _app(api_db_url, jwks_fil, maks_kjoringer_per_time=10, maks_avviste_per_time=3) as k:
        for _ in range(3):
            assert k.post(f"/api/v1/kjor/{sporringer['andres']}", headers=hode, json={}).status_code == 403
        for_grensen = _antall_logg(eier)

        # Det første forsøket over grensen logges, med grunnen.
        r = k.post(f"/api/v1/kjor/{sporringer['andres']}", headers=hode, json={})
        assert r.status_code == 429
        assert "3 avviste forsøk" in r.json()["detail"]
        rad = _siste_logg(eier)
        assert (rad["status"], rad["bruker_id"], str(rad["kjoring_id"])) == (
            "avvist",
            "id-avviste",
            r.json()["kjoring_id"],
        )
        assert "3 avviste forsøk" in rad["grunn"]
        assert _antall_logg(eier) == for_grensen + 1

        # Resten avvises uten loggrad, også spørringer brukeren har tilgang til.
        for sporring in ("andres", "hvem", "hvem", "andres"):
            r = k.post(f"/api/v1/kjor/{sporringer[sporring]}", headers=hode, json={})
            assert r.status_code == 429
            assert "kjoring_id" not in r.json()
        assert _antall_logg(eier) == for_grensen + 1

        # Andre brukere merker ingenting.
        assert (
            k.post(
                f"/api/v1/kjor/{sporringer['hvem']}", headers=_hode(utsteder, sub="id-annen"), json={}
            ).status_code
            == 200
        )


def test_bruker_kommer_inn_igjen_naar_timen_er_omme(
    api_db_url: str, jwks_fil: Path, utsteder: Utsteder, sporringer: dict[str, int], eier: Engine
) -> None:
    """Hun har nådd begge grensene og prøvd mange ganger etterpå. Når timen er omme, slipper hun inn."""
    hode = _hode(utsteder, sub="id-timen-omme")
    with _app(api_db_url, jwks_fil, maks_kjoringer_per_time=2, maks_avviste_per_time=3) as k:
        koder = [
            k.post(f"/api/v1/kjor/{sporringer['hvem']}", headers=hode, json={}).status_code for _ in range(30)
        ]
        assert koder[:2] == [200, 200]
        assert set(koder[2:]) == {429}
        # 2 utførte, 3 avviste og 1 rad for grensen for avviste; de 24 andre forsøkene er ikke logget.
        with eier.connect() as conn:
            assert (
                conn.execute(
                    text("SELECT count(*) FROM kjoring WHERE bruker_id = 'id-timen-omme'")
                ).scalar_one()
                == 6
            )

        motor = k.app.state.kjoremotor
        ekte_klokke = motor.klokke
        motor.klokke = lambda: ekte_klokke() + timedelta(minutes=59)
        assert k.post(f"/api/v1/kjor/{sporringer['hvem']}", headers=hode, json={}).status_code == 429
        motor.klokke = lambda: ekte_klokke() + timedelta(minutes=61)
        r = k.post(f"/api/v1/kjor/{sporringer['hvem']}", headers=hode, json={})
        assert r.status_code == 200
        assert r.json()["rader"] == [["id-timen-omme"]]


def test_tidsavbrudd_logges(
    api: TestClient, sb: dict[str, str], sporringer: dict[str, int], eier: Engine
) -> None:
    r = api.post(f"/api/v1/kjor/{sporringer['treg']}", headers=sb, json={})
    assert r.status_code == 504
    rad = _siste_logg(eier)
    assert (rad["status"], str(rad["kjoring_id"])) == ("tidsavbrudd", r.json()["kjoring_id"])
    assert rad["varighet_ms"] >= 400


def test_fnr_parameter_normaliseres(
    api: TestClient, sb: dict[str, str], sporringer: dict[str, int], varehus_url: str
) -> None:
    fnr = _person_fnr(varehus_url, 1)[0]
    r = api.post(
        f"/api/v1/kjor/{sporringer['en_person']}",
        headers=sb,
        json={"parametre": {"fnr": f"{fnr[:6]} {fnr[6:]}"}},
    )
    assert r.status_code == 200
    assert r.json()["rader"][0][0] == fnr
    r = api.post(
        f"/api/v1/kjor/{sporringer['en_person']}", headers=sb, json={"parametre": {"fnr": "12345678901"}}
    )
    assert r.status_code == 400
    assert "fnr er ikke et gyldig fnr" in r.json()["detail"]


# --- berikelse ---


def test_berik_med_ugyldige_og_dupliserte_nokler(
    api: TestClient, sb: dict[str, str], sporringer: dict[str, int], varehus_url: str, eier: Engine
) -> None:
    fnr = _person_fnr(varehus_url, 3)
    nokler = [fnr[0], f"{fnr[1][:6]} {fnr[1][6:]}", fnr[0], "12345678901", "abc", None, fnr[2], "' OR 1=1 --"]
    r = api.post(
        f"/api/v1/berik/{sporringer['personer']}", headers=sb, json={"nokler": nokler, "formaal": "Sak 7"}
    )
    assert r.status_code == 200, r.text
    svar = r.json()
    assert svar["kolonner"][0] == "nokkel"
    assert sorted(rad[0] for rad in svar["rader"]) == sorted(fnr)
    assert [u["verdi"] for u in svar["ugyldige_nokler"]] == [
        "12345678901",
        "abc",
        "' OR 1=1 --",
    ]  # tomme celler hoppes over
    assert all(u["grunn"] for u in svar["ugyldige_nokler"])
    rad = _siste_logg(eier)
    # B14 (forslag): de normaliserte, gyldige nøklene logges; ugyldige sendes aldri til databasen.
    assert sorted(rad["parametre"]["nokler"]) == sorted(fnr)


def test_berik_med_bare_ugyldige_nokler(
    api: TestClient, sb: dict[str, str], sporringer: dict[str, int]
) -> None:
    svar = api.post(
        f"/api/v1/berik/{sporringer['personer']}", headers=sb, json={"nokler": ["1", "2"], "formaal": "x"}
    ).json()
    assert svar["rader"] == []
    assert len(svar["ugyldige_nokler"]) == 2


def test_berik_for_mange_nokler(
    api: TestClient, sb: dict[str, str], sporringer: dict[str, int], eier: Engine
) -> None:
    r = api.post(
        f"/api/v1/berik/{sporringer['personer']}", headers=sb, json={"nokler": ["1"] * 51, "formaal": "x"}
    )
    assert (r.status_code, r.json()["detail"]) == (400, "Høyst 50 nøkler per kall")
    assert len(_siste_logg(eier)["parametre"]["nokler"]) == 50


def test_berik_krever_formaal(api: TestClient, sb: dict[str, str], sporringer: dict[str, int]) -> None:
    assert (
        api.post(f"/api/v1/berik/{sporringer['personer']}", headers=sb, json={"nokler": []}).status_code
        == 400
    )


# --- styring ---


def test_verifiser_logg_bare_for_styring(
    api: TestClient, sb: dict[str, str], utsteder: Utsteder, sporringer: dict[str, int]
) -> None:
    api.post(f"/api/v1/kjor/{sporringer['hvem']}", headers=sb, json={})
    assert api.get("/api/v1/styring/logg/verifiser", headers=sb).status_code == 403
    r = api.get("/api/v1/styring/logg/verifiser", headers=_hode(utsteder, groups=["dataansvarlige"]))
    assert r.status_code == 200
    svar = r.json()
    assert svar["ok"] is True and svar["antall"] > 0 and svar["feil"] == []


def test_verifiser_finner_manipulering(api: TestClient, utsteder: Utsteder, eier: Engine) -> None:
    with eier.begin() as conn:
        conn.execute(text("ALTER TABLE kjoring DISABLE TRIGGER USER"))
        conn.execute(text("UPDATE kjoring SET formaal = 'endret' WHERE id = (SELECT min(id) FROM kjoring)"))
        conn.execute(text("ALTER TABLE kjoring ENABLE TRIGGER USER"))
    svar = api.get(
        "/api/v1/styring/logg/verifiser", headers=_hode(utsteder, groups=["dataansvarlige"])
    ).json()
    assert svar["ok"] is False
    assert svar["feil_totalt"] == 1


def test_kontrolltegn_i_formaal_og_parametere_logges_likevel(
    api: TestClient, sb: dict[str, str], sporringer: dict[str, int], eier: Engine
) -> None:
    """NUL kan ikke lagres i Postgres. Forsøket skal avvises og likevel logges, ikke gi 500 uten loggrad."""
    r = api.post(
        f"/api/v1/kjor/{sporringer['virksomheter']}",
        headers=sb,
        json={
            "parametre": {"fra": "2025-01-01", "til": "2025-01-01", "x\x00": "a\x00b"},
            "formaal": "sak\x00 1",
        },
    )
    assert r.status_code == 400
    rad = _siste_logg(eier)
    assert (rad["status"], rad["formaal"]) == ("avvist", "sak\ufffd 1")
    assert rad["parametre"]["x\ufffd"] == "a\ufffdb"


def test_store_verdier_kortes_ned_i_loggen_ved_avvisning(
    api: TestClient, sb: dict[str, str], sporringer: dict[str, int], eier: Engine
) -> None:
    parametre = {"fra": "x" * 100_000, "til": ["y"] * 10_000, **{f"p{i}": i for i in range(200)}}
    r = api.post(f"/api/v1/kjor/{sporringer['andres']}", headers=sb, json={"parametre": parametre})
    assert r.status_code == 403
    lagret = _siste_logg(eier)["parametre"]
    assert len(lagret) == 50
    assert len(lagret["fra"]) == 1000
    assert len(lagret["til"]) == 50


def test_sql_hash_er_alltid_hashen_av_versjonens_sql(
    api: TestClient, sb: dict[str, str], sporringer: dict[str, int], eier: Engine, varehus_url: str
) -> None:
    """Uansett status: ok, berikelse (med merkelapp), avvist og tidsavbrudd."""
    kall = [
        (f"/api/v1/kjor/{sporringer['hvem']}", {}, 200),
        (
            f"/api/v1/berik/{sporringer['personer']}",
            {"nokler": _person_fnr(varehus_url, 2), "formaal": "x"},
            200,
        ),
        (f"/api/v1/berik/{sporringer['personer']}", {"nokler": []}, 400),
        (f"/api/v1/kjor/{sporringer['treg']}", {}, 504),
    ]
    for url, inn, kode in kall:
        r = api.post(url, headers=sb, json=inn)
        assert r.status_code == kode, r.text
        with eier.connect() as conn:
            sql, sql_hash = conn.execute(
                text(
                    "SELECT v.sql, k.sql_hash FROM kjoring k JOIN sporring_versjon v ON v.id = k.versjon_id "
                    "WHERE k.kjoring_id = :k"
                ),
                {"k": r.json()["kjoring_id"]},
            ).one()
        assert sql_hash == logg.sha256(sql), url


@pytest.mark.parametrize("navn", ["brutt", "brutt_databricks"])
def test_token_lekker_ikke_naar_tilkoblingen_feiler(
    api: TestClient,
    sb: dict[str, str],
    sporringer: dict[str, int],
    eier: Engine,
    caplog: pytest.LogCaptureFixture,
    navn: str,
) -> None:
    with caplog.at_level("DEBUG"):
        r = api.post(f"/api/v1/kjor/{sporringer[navn]}", headers=sb, json={})
    assert (r.status_code, r.json()["detail"]) == (502, "Datavarehuset svarte med en feil")
    assert HEMMELIG_TOKEN not in r.text
    assert "feilet mot plattformen" in caplog.text
    assert HEMMELIG_TOKEN not in caplog.text
    for post in caplog.records:
        assert post.exc_info is None or HEMMELIG_TOKEN not in repr(post.exc_info[1])
    rad = _siste_logg(eier)
    assert rad["status"] == "feil"
    assert HEMMELIG_TOKEN not in str(rad)


def test_kolonnetyper_utledes_av_verdiene() -> None:
    from datetime import UTC, date, datetime
    from decimal import Decimal

    from app.kjoring import kolonnetyper

    rader = [
        (None, None, None, None, None, None, None),
        ("a", 1, Decimal("1.5"), date(2020, 1, 2), datetime(2020, 1, 2, 3, 4, tzinfo=UTC), True, None),
    ]
    kolonner = ["t", "h", "d", "dato", "tid", "b", "tom"]
    assert kolonnetyper(kolonner, rader) == ["tekst", "tall", "tall", "dato", "tidspunkt", "boolsk", "tekst"]
    assert kolonnetyper(["a"], []) == ["tekst"]
