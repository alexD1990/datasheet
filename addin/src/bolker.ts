// Store svar skrives i bolker, så hver forespørsel fra Office.js holder seg godt under grensen for
// hvor mye data ett kall kan ha (omtrent 5 MB). 20 000 celler per bolk er trygt også med lange
// tekster.
export const MAKS_CELLER_PER_BOLK = 20_000;

/** Antall rader per bolk for en tabell med `antallKolonner` kolonner. Minst 1. */
export function raderPerBolk(antallKolonner: number, maksCeller = MAKS_CELLER_PER_BOLK): number {
  return Math.max(1, Math.floor(maksCeller / Math.max(1, antallKolonner)));
}

/** Deler radene i bolker som hver har høyst `maksCeller` celler (minst én rad per bolk). */
export function iBolker<T>(rader: readonly T[][], antallKolonner: number, maksCeller = MAKS_CELLER_PER_BOLK): T[][][] {
  const n = raderPerBolk(antallKolonner, maksCeller);
  const ut: T[][][] = [];
  for (let i = 0; i < rader.length; i += n) ut.push(rader.slice(i, i + n));
  return ut;
}

/** Kolonnebokstaver: 0 → A, 25 → Z, 26 → AA. */
export function kolonnenavn(indeks: number): string {
  let n = indeks + 1;
  let s = "";
  while (n > 0) {
    const r = (n - 1) % 26;
    s = String.fromCharCode(65 + r) + s;
    n = Math.floor((n - 1) / 26);
  }
  return s;
}

/** A1-adresse for en celle (0-basert rad og kolonne). */
export function celleadresse(rad: number, kolonne: number): string {
  return `${kolonnenavn(kolonne)}${rad + 1}`;
}

/** Tolker «A1» eller «A1:C10» til 0-basert start og størrelse. */
export function tolkAdresse(adresse: string): { rad: number; kolonne: number; rader: number; kolonner: number } {
  const m = /^\s*(?:'?[^!]*'?!)?\$?([A-Z]+)\$?(\d+)(?::\$?([A-Z]+)\$?(\d+))?\s*$/i.exec(adresse);
  if (!m?.[1] || !m[2]) throw new Error(`ugyldig adresse: ${adresse}`);
  const kol = (b: string): number => {
    let s = 0;
    const store = b.toUpperCase();
    for (let i = 0; i < store.length; i++) s = s * 26 + store.charCodeAt(i) - 64;
    return s - 1;
  };
  const r1 = Number(m[2]) - 1;
  const k1 = kol(m[1]);
  const r2 = m[4] ? Number(m[4]) - 1 : r1;
  const k2 = m[3] ? kol(m[3]) : k1;
  return {
    rad: Math.min(r1, r2),
    kolonne: Math.min(k1, k2),
    rader: Math.abs(r2 - r1) + 1,
    kolonner: Math.abs(k2 - k1) + 1,
  };
}
