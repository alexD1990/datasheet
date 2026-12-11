// Syntetiske nøkler til testene (Tenor: måned + 80), laget med kontrollsifrene.
import { mod11 } from "../src/nokkeltyper";

/** Gyldig syntetisk fnr for dag/måned/år og et løpenummer. Hopper over numre uten gyldig siffer. */
export function lagFnr(dag: number, mnd: number, aar: number, start = 100): string {
  for (let lop = start; lop < 1000; lop++) {
    const ni = `${String(dag).padStart(2, "0")}${String(mnd + 80).padStart(2, "0")}${String(aar % 100).padStart(2, "0")}${String(lop).padStart(3, "0")}`;
    const k1 = mod11(ni, [3, 7, 6, 1, 8, 9, 4, 5, 2]);
    if (k1 === null) continue;
    const k2 = mod11(ni + String(k1), [5, 4, 3, 2, 7, 6, 5, 4, 3, 2]);
    if (k2 === null) continue;
    return `${ni}${k1}${k2}`;
  }
  throw new Error("fant ikke noe gyldig fnr");
}

export function lagOrgnr(start: number): string {
  for (let n = start; ; n++) {
    const atte = String(n).padStart(8, "0");
    const k = mod11(atte, [3, 2, 7, 6, 5, 4, 3, 2]);
    if (k !== null) return atte + String(k);
  }
}

export function lagKontonr(start: number): string {
  for (let n = start; ; n++) {
    const ti = String(n).padStart(10, "0");
    const k = mod11(ti, [5, 4, 3, 2, 7, 6, 5, 4, 3, 2]);
    if (k !== null) return ti + String(k);
  }
}
