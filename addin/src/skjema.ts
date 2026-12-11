// Parameterskjemaet: felt laget fra de erklærte typene, og validering før kjøring. Serveren
// validerer på nytt (api/app/kjoring.py); her er målet å gi brukeren en tydelig melding tidlig.
import { NOKKELTYPER, proev, type Nokkeltype } from "./nokkeltyper";

export type Parametertype = "tekst" | "tall" | "dato" | Nokkeltype;

export interface ParameterDef {
  navn: string;
  type: string;
  pakrevd: boolean;
  er_liste: boolean;
  beskrivelse: string;
}

export const MAKS_TEKSTLENGDE = 1000;
// eslint-disable-next-line no-control-regex -- å finne kontrolltegn er hele poenget
const KONTROLLTEGN = /[\u0000-\u0008\u000b\u000c\u000e-\u001f]/;

export type Resultat<T> = { ok: true; verdi: T } | { ok: false; feil: string };

/** Hint som vises i feltet. */
export function hint(type: string): string {
  switch (type) {
    case "dato":
      return "DD.MM.ÅÅÅÅ";
    case "tall":
      return "Tall, f.eks. 1500 eller 12,5";
    case "fnr":
      return "11 sifre";
    case "orgnr":
      return "9 sifre";
    case "kontonr":
      return "11 sifre";
    default:
      return "";
  }
}

function dato(raa: string): Resultat<string> {
  const norsk = /^(\d{1,2})\.(\d{1,2})\.(\d{4})$/.exec(raa);
  const iso = /^(\d{4})-(\d{2})-(\d{2})$/.exec(raa);
  const [aar, mnd, dag] = norsk ? [norsk[3], norsk[2], norsk[1]] : iso ? [iso[1], iso[2], iso[3]] : [];
  if (!aar || !mnd || !dag) return { ok: false, feil: "må være en dato (DD.MM.ÅÅÅÅ)" };
  const d = new Date(Date.UTC(Number(aar), Number(mnd) - 1, Number(dag)));
  if (d.getUTCFullYear() !== Number(aar) || d.getUTCMonth() !== Number(mnd) - 1 || d.getUTCDate() !== Number(dag)) {
    return { ok: false, feil: "er ikke en gyldig dato" };
  }
  return { ok: true, verdi: `${aar}-${mnd.padStart(2, "0")}-${dag.padStart(2, "0")}` };
}

/** Validerer og normaliserer én verdi av en type. Verdien sendes som tekst; serveren tolker den. */
export function validerVerdi(type: string, raa: string): Resultat<string> {
  const v = raa.trim();
  if (type === "tekst") {
    if (raa.length > MAKS_TEKSTLENGDE) return { ok: false, feil: `kan ha høyst ${MAKS_TEKSTLENGDE} tegn` };
    if (KONTROLLTEGN.test(raa)) return { ok: false, feil: "har ugyldige tegn" };
    return { ok: true, verdi: raa };
  }
  if (type === "tall") {
    const t = v.replace(/[\s\u00a0]/g, "").replace(",", ".");
    if (!/^-?\d+(\.\d+)?$/.test(t)) return { ok: false, feil: "må være et tall" };
    return { ok: true, verdi: t };
  }
  if (type === "dato") return dato(v);
  if ((NOKKELTYPER as readonly string[]).includes(type)) {
    const r = proev(type as Nokkeltype, v);
    return "nokkel" in r ? { ok: true, verdi: r.nokkel } : { ok: false, feil: `er ikke et gyldig ${type}: ${r.grunn}` };
  }
  return { ok: false, feil: `har ukjent type ${type}` };
}

/** Deler et listefelt på linjeskift, komma og semikolon. Tekstlister deles bare på linjeskift. */
export function delListe(type: string, raa: string): string[] {
  const skille = type === "tekst" ? /\r?\n/ : /[\r\n,;]+/;
  return raa.split(skille).map((s) => s.trim()).filter((s) => s.length > 0);
}

/** Validerer et helt skjema. Gir parameterne som skal sendes, eller feil per felt. */
export function validerSkjema(
  defs: readonly ParameterDef[],
  felt: Readonly<Record<string, string>>,
): { ok: true; parametre: Record<string, string | string[]> } | { ok: false; feil: Record<string, string> } {
  const parametre: Record<string, string | string[]> = {};
  const feil: Record<string, string> = {};
  for (const d of defs) {
    const raa = felt[d.navn] ?? "";
    if (!raa.trim()) {
      if (d.pakrevd) feil[d.navn] = "må fylles ut";
      continue;
    }
    if (d.er_liste) {
      const verdier: string[] = [];
      for (const del of delListe(d.type, raa)) {
        const r = validerVerdi(d.type, del);
        if (!r.ok) {
          feil[d.navn] = `«${del}» ${r.feil}`;
          break;
        }
        verdier.push(r.verdi);
      }
      parametre[d.navn] = verdier;
    } else {
      const r = validerVerdi(d.type, raa);
      if (r.ok) parametre[d.navn] = r.verdi;
      else feil[d.navn] = r.feil;
    }
  }
  return Object.keys(feil).length ? { ok: false, feil } : { ok: true, parametre };
}
