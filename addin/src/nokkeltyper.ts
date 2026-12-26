// Nøkkeltyper: fødselsnummer, organisasjonsnummer og kontonummer. Samme regler som
// api/app/nokkeltyper.py, så tillegget kan gjenkjenne typen i en markering. Serveren har det siste
// ordet om hva som er gyldig.

export type Nokkeltype = "fnr" | "orgnr" | "kontonr" | "regnr" | "kundenr" | "varenr";
export const NOKKELTYPER: readonly Nokkeltype[] = ["fnr", "orgnr", "kontonr", "regnr", "kundenr", "varenr"];

export const NOKKELNAVN: Record<Nokkeltype, string> = {
  fnr: "fødselsnumre",
  orgnr: "organisasjonsnumre",
  kontonr: "kontonumre",
  regnr: "kjennemerker",
  kundenr: "kundenumre",
  varenr: "varenumre",
};

export const NOKKELNAVN_ENTALL: Record<Nokkeltype, string> = {
  fnr: "fødselsnummer",
  orgnr: "organisasjonsnummer",
  kontonr: "kontonummer",
  regnr: "kjennemerke",
  kundenr: "kundenummer",
  varenr: "varenummer",
};

const KONTO_VEKTER = [5, 4, 3, 2, 7, 6, 5, 4, 3, 2];
const ORGNR_VEKTER = [3, 2, 7, 6, 5, 4, 3, 2];
const FNR_VEKTER_1 = [3, 7, 6, 1, 8, 9, 4, 5, 2];
const FNR_VEKTER_2 = [5, 4, 3, 2, 7, 6, 5, 4, 3, 2];
const SKILLETEGN = /[\s.-]/g;

export class UgyldigNokkel extends Error {}

export function mod11(siffer: string, vekter: readonly number[]): number | null {
  let sum = 0;
  for (let i = 0; i < vekter.length; i++) sum += Number(siffer[i]) * (vekter[i] ?? 0);
  const k = 11 - (sum % 11);
  if (k === 11) return 0;
  if (k === 10) return null;
  return k;
}

function somTekst(verdi: unknown): string {
  if (verdi === null || verdi === undefined) throw new UgyldigNokkel("tom");
  if (typeof verdi === "boolean") throw new UgyldigNokkel("ikke et tall");
  if (typeof verdi === "number") {
    if (!Number.isInteger(verdi)) throw new UgyldigNokkel("ikke et heltall");
    return String(verdi);
  }
  if (typeof verdi !== "string") throw new UgyldigNokkel("ikke tekst eller tall");
  const t = verdi.trim();
  if (!t) throw new UgyldigNokkel("tom");
  return t;
}

const erSiffer = (t: string): boolean => /^\d+$/.test(t);

export function normaliserFnr(verdi: unknown): string {
  let k = somTekst(verdi).replace(SKILLETEGN, "");
  if (!erSiffer(k)) throw new UgyldigNokkel("ikke bare sifre");
  if (k.length === 10) k = "0" + k;
  if (k.length !== 11) throw new UgyldigNokkel("må ha 11 sifre");
  let dag = Number(k.slice(0, 2));
  let mnd = Number(k.slice(2, 4));
  if (dag > 40) dag -= 40; // D-nummer
  if (mnd > 80) mnd -= 80; // syntetisk (Tenor)
  else if (mnd > 40) mnd -= 40; // syntetisk (NAV)
  if (!(dag >= 1 && dag <= 31 && mnd >= 1 && mnd <= 12)) throw new UgyldigNokkel("ugyldig dato");
  const k1 = mod11(k.slice(0, 9), FNR_VEKTER_1);
  const k2 = mod11(k.slice(0, 10), FNR_VEKTER_2);
  if (k1 === null || k1 !== Number(k[9]) || k2 === null || k2 !== Number(k[10])) {
    throw new UgyldigNokkel("feil kontrollsiffer");
  }
  return k;
}

export function normaliserOrgnr(verdi: unknown): string {
  const t = somTekst(verdi).toUpperCase().replace(/^NO\s*|\s*MVA$/g, "");
  const k = t.replace(SKILLETEGN, "");
  if (!erSiffer(k)) throw new UgyldigNokkel("ikke bare sifre");
  if (k.length !== 9) throw new UgyldigNokkel("må ha 9 sifre");
  if (mod11(k.slice(0, 8), ORGNR_VEKTER) !== Number(k[8])) throw new UgyldigNokkel("feil kontrollsiffer");
  return k;
}

export function normaliserKontonr(verdi: unknown): string {
  let k = somTekst(verdi).toUpperCase().replace(SKILLETEGN, "");
  if (k.startsWith("NO") && k.length === 15 && erSiffer(k.slice(2))) k = k.slice(4);
  if (!erSiffer(k)) throw new UgyldigNokkel("ikke bare sifre");
  if (k.length === 10) k = "0" + k;
  if (k.length !== 11) throw new UgyldigNokkel("må ha 11 sifre");
  if (mod11(k.slice(0, 10), KONTO_VEKTER) !== Number(k[10])) throw new UgyldigNokkel("feil kontrollsiffer");
  return k;
}

export function normaliserRegnr(verdi: unknown): string {
  const k = somTekst(verdi).toUpperCase().replace(SKILLETEGN, "");
  if (!/^[A-Z]{2}\d{5}$/.test(k)) throw new UgyldigNokkel("må ha 2 bokstaver og 5 sifre (f.eks. AB12345)");
  return k;
}

export function normaliserKundenr(verdi: unknown): string {
  const t = somTekst(verdi).toUpperCase().replace(/\s+/g, "");
  const m = /^K-?(\d{5,8})$/.exec(t);
  if (!m) throw new UgyldigNokkel("må være på formen K-100001");
  return `K-${m[1]}`;
}

export function normaliserVarenr(verdi: unknown): string {
  const t = somTekst(verdi).toUpperCase().replace(/\s+/g, "");
  const m = /^SKU-?(\d{4,8})$/.exec(t);
  if (!m) throw new UgyldigNokkel("må være på formen SKU-1001");
  return `SKU-${m[1]}`;
}

const NORMALISERING: Record<Nokkeltype, (v: unknown) => string> = {
  fnr: normaliserFnr,
  orgnr: normaliserOrgnr,
  kontonr: normaliserKontonr,
  regnr: normaliserRegnr,
  kundenr: normaliserKundenr,
  varenr: normaliserVarenr,
};

export function normaliser(type: Nokkeltype, verdi: unknown): string {
  return NORMALISERING[type](verdi);
}

/** Normalisert nøkkel, eller grunnen til at den er ugyldig. */
export function proev(type: Nokkeltype, verdi: unknown): { nokkel: string } | { grunn: string } {
  try {
    return { nokkel: normaliser(type, verdi) };
  } catch (e) {
    if (e instanceof UgyldigNokkel) return { grunn: e.message };
    throw e;
  }
}

export function erTom(verdi: unknown): boolean {
  return verdi === null || verdi === undefined || (typeof verdi === "string" && !verdi.trim());
}
