"""Nøkkeltyper: fødselsnummer, organisasjonsnummer og kontonummer.

Kontrollsifferlogikken bygger på `norsk.py` fra kontoscript (kopiert til
`demo/varehus/generator/kontoscript/norsk.py`, commit 989dee1), med typehint, grunn for hvorfor en
nøkkel er ugyldig, og normalisering av vanlige skrivemåter fra Excel.

Ugyldige nøkler sendes aldri til databasen. De returneres til tillegget med en grunn.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

Nokkeltype = Literal["fnr", "orgnr", "kontonr", "regnr", "kundenr", "varenr"]
NOKKELTYPER: tuple[Nokkeltype, ...] = ("fnr", "orgnr", "kontonr", "regnr", "kundenr", "varenr")

KONTO_VEKTER = (5, 4, 3, 2, 7, 6, 5, 4, 3, 2)
ORGNR_VEKTER = (3, 2, 7, 6, 5, 4, 3, 2)
FNR_VEKTER_1 = (3, 7, 6, 1, 8, 9, 4, 5, 2)
FNR_VEKTER_2 = (5, 4, 3, 2, 7, 6, 5, 4, 3, 2)

_SKILLETEGN = re.compile(r"[\s.\-]")


class UgyldigNokkel(ValueError):
    """Verdien er ikke en gyldig nøkkel. Meldingen er grunnen, på norsk, til brukeren."""


@dataclass(frozen=True)
class UgyldigVerdi:
    verdi: str
    grunn: str


def mod11(siffer: str, vekter: tuple[int, ...]) -> int | None:
    """Kontrollsiffer etter MOD11, eller None hvis tallserien ikke kan ha et gyldig siffer."""
    k = 11 - sum(int(s) * v for s, v in zip(siffer, vekter, strict=True)) % 11
    if k == 11:
        return 0
    if k == 10:
        return None
    return k


def _som_tekst(verdi: object) -> str:
    if verdi is None:
        raise UgyldigNokkel("tom")
    if isinstance(verdi, bool):
        raise UgyldigNokkel("ikke et tall")
    if isinstance(verdi, float):
        if not verdi.is_integer():
            raise UgyldigNokkel("ikke et heltall")
        verdi = int(verdi)
    tekst = str(verdi).strip()
    if not tekst:
        raise UgyldigNokkel("tom")
    return tekst


def normaliser_fnr(verdi: object) -> str:
    """Fødselsnummer eller D-nummer, også syntetiske (Tenor: måned + 80, NAV: måned + 40).

    Godtar mellomrom og punktum, og legger på ledende null når Excel har fjernet den (10 sifre).
    """
    kompakt = _SKILLETEGN.sub("", _som_tekst(verdi))
    if not kompakt.isdigit():
        raise UgyldigNokkel("ikke bare sifre")
    if len(kompakt) == 10:
        kompakt = "0" + kompakt
    if len(kompakt) != 11:
        raise UgyldigNokkel("må ha 11 sifre")
    dag, mnd = int(kompakt[:2]), int(kompakt[2:4])
    if dag > 40:  # D-nummer
        dag -= 40
    if mnd > 80:  # syntetisk (Tenor)
        mnd -= 80
    elif mnd > 40:  # syntetisk (NAV)
        mnd -= 40
    if not (1 <= dag <= 31 and 1 <= mnd <= 12):
        raise UgyldigNokkel("ugyldig dato")
    k1 = mod11(kompakt[:9], FNR_VEKTER_1)
    k2 = mod11(kompakt[:10], FNR_VEKTER_2)
    if k1 is None or k1 != int(kompakt[9]) or k2 is None or k2 != int(kompakt[10]):
        raise UgyldigNokkel("feil kontrollsiffer")
    return kompakt


def normaliser_orgnr(verdi: object) -> str:
    """Organisasjonsnummer. Godtar «NO 912 345 678 MVA» og mellomrom."""
    tekst = _som_tekst(verdi).upper()
    tekst = re.sub(r"^NO\s*|\s*MVA$", "", tekst)
    kompakt = _SKILLETEGN.sub("", tekst)
    if not kompakt.isdigit():
        raise UgyldigNokkel("ikke bare sifre")
    if len(kompakt) != 9:
        raise UgyldigNokkel("må ha 9 sifre")
    if mod11(kompakt[:8], ORGNR_VEKTER) != int(kompakt[8]):
        raise UgyldigNokkel("feil kontrollsiffer")
    return kompakt


def normaliser_kontonr(verdi: object) -> str:
    """Kontonummer. Godtar «1234.56.78903», mellomrom, norsk IBAN og manglende ledende null."""
    kompakt = _SKILLETEGN.sub("", _som_tekst(verdi).upper())
    if kompakt.startswith("NO") and len(kompakt) == 15 and kompakt[2:].isdigit():
        kompakt = kompakt[4:]
    if not kompakt.isdigit():
        raise UgyldigNokkel("ikke bare sifre")
    if len(kompakt) == 10:
        kompakt = "0" + kompakt
    if len(kompakt) != 11:
        raise UgyldigNokkel("må ha 11 sifre")
    if mod11(kompakt[:10], KONTO_VEKTER) != int(kompakt[10]):
        raise UgyldigNokkel("feil kontrollsiffer")
    return kompakt


def normaliser_regnr(verdi: object) -> str:
    """Norsk kjennemerke (2 bokstaver + 5 sifre, f.eks. AB12345 eller EL 90123)."""
    kompakt = _SKILLETEGN.sub("", _som_tekst(verdi).upper())
    if not re.fullmatch(r"[A-Z]{2}\d{5}", kompakt):
        raise UgyldigNokkel("må ha 2 bokstaver og 5 sifre (f.eks. AB12345)")
    return kompakt


def normaliser_kundenr(verdi: object) -> str:
    """Kundenummer (f.eks. K-100001 eller K100001)."""
    tekst = re.sub(r"\s+", "", _som_tekst(verdi).upper())
    m = re.fullmatch(r"K-?(\d{5,8})", tekst)
    if not m:
        raise UgyldigNokkel("må være på formen K-100001")
    return f"K-{m[1]}"


def normaliser_varenr(verdi: object) -> str:
    """Varenummer / SKU (f.eks. SKU-1001)."""
    tekst = re.sub(r"\s+", "", _som_tekst(verdi).upper())
    m = re.fullmatch(r"SKU-?(\d{4,8})", tekst)
    if not m:
        raise UgyldigNokkel("må være på formen SKU-1001")
    return f"SKU-{m[1]}"


NORMALISERING = {
    "fnr": normaliser_fnr,
    "orgnr": normaliser_orgnr,
    "kontonr": normaliser_kontonr,
    "regnr": normaliser_regnr,
    "kundenr": normaliser_kundenr,
    "varenr": normaliser_varenr,
}


def normaliser(nokkeltype: str, verdi: object) -> str:
    try:
        return NORMALISERING[nokkeltype](verdi)
    except KeyError:
        raise ValueError(f"ukjent nøkkeltype {nokkeltype!r}") from None


def normaliser_liste(nokkeltype: str, verdier: list[object]) -> tuple[list[str], list[UgyldigVerdi]]:
    """Normaliserer en liste med nøkler. Gir (gyldige uten duplikater i opprinnelig rekkefølge,
    ugyldige med grunn). Tomme celler hoppes over uten å regnes som ugyldige."""
    gyldige: dict[str, None] = {}
    ugyldige: list[UgyldigVerdi] = []
    for verdi in verdier:
        if verdi is None or (isinstance(verdi, str) and not verdi.strip()):
            continue
        try:
            gyldige.setdefault(normaliser(nokkeltype, verdi), None)
        except UgyldigNokkel as e:
            ugyldige.append(UgyldigVerdi(verdi=str(verdi), grunn=str(e)))
    return list(gyldige), ugyldige
