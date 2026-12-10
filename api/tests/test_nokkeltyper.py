"""Nøkkeltyper: normalisering og grunn for ugyldige nøkler. Bare syntetiske numre."""

from __future__ import annotations

import pytest

from app.nokkeltyper import (
    UgyldigNokkel,
    UgyldigVerdi,
    mod11,
    normaliser,
    normaliser_fnr,
    normaliser_kontonr,
    normaliser_liste,
    normaliser_orgnr,
)

# Syntetiske numre fra demo-varehuset (Tenor: måned + 80).
FNR = "22819646523"
FNR_2 = "21919207059"
ORGNR = "978424538"


def _lag_fnr(dag: int, mnd: int, aar: int, ind: int = 123) -> str:
    base = f"{dag:02d}{mnd:02d}{aar % 100:02d}{ind:03d}"
    k1 = mod11(base, (3, 7, 6, 1, 8, 9, 4, 5, 2))
    assert k1 is not None
    k2 = mod11(base + str(k1), (5, 4, 3, 2, 7, 6, 5, 4, 3, 2))
    assert k2 is not None
    return f"{base}{k1}{k2}"


def _lag_kontonr(base: str = "9601123456") -> str:
    k = mod11(base, (5, 4, 3, 2, 7, 6, 5, 4, 3, 2))
    assert k is not None
    return base + str(k)


@pytest.mark.parametrize("verdi", [FNR, f" {FNR} ", "228196 46523", "228196.46523", int(FNR)])
def test_fnr_normaliseres(verdi: object) -> None:
    assert normaliser_fnr(verdi) == FNR


def test_fnr_med_tapt_ledende_null() -> None:
    fnr = None
    for ind in range(100, 200):
        try:
            fnr = _lag_fnr(5, 81, 1990, ind)  # 05.01.1990, Tenor
            break
        except AssertionError:
            continue
    assert fnr and fnr.startswith("0")
    assert normaliser_fnr(int(fnr)) == fnr
    assert normaliser_fnr(float(int(fnr))) == fnr


def test_d_nummer_godtas() -> None:
    for ind in range(100, 200):
        try:
            d = _lag_fnr(41 + 3, 85, 1985, ind)  # D-nummer: dag + 40, Tenor-måned
            break
        except AssertionError:
            continue
    assert normaliser_fnr(d) == d


@pytest.mark.parametrize(
    ("verdi", "grunn"),
    [
        ("", "tom"),
        (None, "tom"),
        ("abc", "ikke bare sifre"),
        ("123", "må ha 11 sifre"),
        ("22819646524", "feil kontrollsiffer"),
        ("32819646523", "ugyldig dato"),
        ("22999646523", "ugyldig dato"),
        (1.5, "ikke et heltall"),
        (True, "ikke et tall"),
    ],
)
def test_ugyldig_fnr_gir_grunn(verdi: object, grunn: str) -> None:
    with pytest.raises(UgyldigNokkel, match=grunn):
        normaliser_fnr(verdi)


@pytest.mark.parametrize("verdi", [ORGNR, "978 424 538", "NO 978 424 538 MVA", "no978424538mva", int(ORGNR)])
def test_orgnr_normaliseres(verdi: object) -> None:
    assert normaliser_orgnr(verdi) == ORGNR


@pytest.mark.parametrize(
    ("verdi", "grunn"), [("978424539", "feil kontrollsiffer"), ("97842453", "må ha 9 sifre")]
)
def test_ugyldig_orgnr(verdi: str, grunn: str) -> None:
    with pytest.raises(UgyldigNokkel, match=grunn):
        normaliser_orgnr(verdi)


def test_kontonr_normaliseres() -> None:
    nr = _lag_kontonr()
    for verdi in (
        nr,
        f"{nr[:4]}.{nr[4:6]}.{nr[6:]}",
        f"{nr[:4]} {nr[4:6]} {nr[6:]}",
        f"NO93 {nr[:4]} {nr[4:8]} {nr[8:]}",
    ):
        assert normaliser_kontonr(verdi) == nr


def test_kontonr_med_tapt_ledende_null() -> None:
    nr = _lag_kontonr("0530123456")
    assert normaliser_kontonr(int(nr)) == nr


def test_ugyldig_kontonr() -> None:
    nr = _lag_kontonr()
    feil = nr[:10] + str((int(nr[10]) + 1) % 10)
    with pytest.raises(UgyldigNokkel, match="feil kontrollsiffer"):
        normaliser_kontonr(feil)


def test_liste_fjerner_duplikater_og_tomme_og_gir_grunn() -> None:
    gyldige, ugyldige = normaliser_liste("fnr", [FNR, " 228196 46523", None, "", FNR_2, "123", "22819646524"])
    assert gyldige == [FNR, FNR_2]
    assert ugyldige == [
        UgyldigVerdi("123", "må ha 11 sifre"),
        UgyldigVerdi("22819646524", "feil kontrollsiffer"),
    ]


def test_ukjent_nokkeltype() -> None:
    with pytest.raises(ValueError, match="ukjent nøkkeltype"):
        normaliser("personnummer", FNR)


def test_injeksjonsforsok_er_ugyldig_nokkel() -> None:
    gyldige, ugyldige = normaliser_liste("fnr", ["' OR 1=1 --", "22819646523; DROP TABLE person"])
    assert gyldige == []
    assert [u.grunn for u in ugyldige] == ["ikke bare sifre", "ikke bare sifre"]
