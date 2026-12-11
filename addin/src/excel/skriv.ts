// Felles skriving som bygger på ExcelFlate: områder og tabeller i bolker, gyldige navn.
import { MAKS_CELLER_PER_BOLK, iBolker } from "../bolker";
import type { Celleverdi, ExcelFlate, Kolonneformat, TabellInfo } from "./flate";

/** En kolonne formateres som tekst hvis den har minst én tekstverdi (nøkler, koder). Brukes når svaret
 * ikke har kolonnetyper. */
export function tekstkolonner(rader: readonly Celleverdi[][]): boolean[] {
  const antall = Math.max(0, ...rader.map((r) => r.length));
  return Array.from({ length: antall }, (_, k) => rader.some((r) => typeof r[k] === "string"));
}

// Kolonner med nøkler skal være tekst, også når verdiene ser ut som tall (orgnr 923456789).
const NOKKELKOLONNE = /(^|_)(fnr|orgnr|kontonr|nokkel)(_|$)|fodselsnummer|organisasjonsnummer|kontonummer|personnummer/i;

/** Kolonnen har nøkler: navnet sier det, eller alle verdiene er tekst med bare sifre og fast lengde (minst 4). */
export function erNokkelkolonne(navn: string, verdier: readonly Celleverdi[]): boolean {
  if (NOKKELKOLONNE.test(navn)) return true;
  const fylt = verdier.filter((v): v is string | number => v !== null && v !== "");
  if (fylt.length === 0 || fylt.some((v) => typeof v !== "string")) return false;
  const lengde = String(fylt[0]).length;
  return lengde >= 4 && fylt.every((v) => /^\d+$/.test(String(v)) && String(v).length === lengde);
}

const MS_PER_DAG = 86_400_000;
const EXCEL_NULLDAG_MS = Date.UTC(1899, 11, 30);

/** Excel-dagnummer for en ISO-dato (`2020-03-15`) eller et ISO-tidspunkt (lokal tid). Null hvis det ikke er en dato. */
export function tilDagnummer(v: Celleverdi): number | null {
  if (typeof v !== "string") return null;
  const d = /^(\d{4})-(\d{2})-(\d{2})$/.exec(v);
  if (d) return (Date.UTC(Number(d[1]), Number(d[2]) - 1, Number(d[3])) - EXCEL_NULLDAG_MS) / MS_PER_DAG;
  if (!/^\d{4}-\d{2}-\d{2}T/.test(v)) return null;
  const t = new Date(v);
  if (Number.isNaN(t.getTime())) return null;
  const lokal = Date.UTC(t.getFullYear(), t.getMonth(), t.getDate(), t.getHours(), t.getMinutes(), t.getSeconds());
  return (lokal - EXCEL_NULLDAG_MS) / MS_PER_DAG;
}

/** Formatene og verdiene som skrives, ut fra kolonnetypene i svaret (`kolonnetyper`) og navnene. Datoer
 * blir Excel-dagnummer med datoformat, nøkler blir tekst, og uten typer faller det tilbake på «tekst
 * hvis det finnes tekstverdier». Overskriften er ikke med i `rader`. */
export function forbered(
  kolonner: readonly string[],
  typer: readonly string[] | undefined,
  rader: readonly Celleverdi[][],
): { rader: Celleverdi[][]; formater: Kolonneformat[] } {
  const fallback = tekstkolonner(rader);
  const formater = kolonner.map((navn, k): Kolonneformat => {
    const verdier = rader.map((r) => r[k] ?? null);
    const type = typer?.[k];
    if (erNokkelkolonne(navn, verdier)) return "tekst";
    if (type === "dato") return "dato";
    if (type === "tidspunkt") return "tidspunkt";
    if (type === "tall" || type === "boolsk") return "standard";
    return type === "tekst" || fallback[k] ? "tekst" : "standard";
  });
  const ut = rader.map((r) =>
    kolonner.map((_, k): Celleverdi => {
      const v = r[k] ?? null;
      const f = formater[k];
      if (v === null) return null;
      if (f === "dato" || f === "tidspunkt") return tilDagnummer(v) ?? v;
      if (f === "tekst" && typeof v === "number") return String(v);
      return v;
    }),
  );
  return { rader: ut, formater };
}

export async function skrivOmrade(
  excel: ExcelFlate,
  ark: string,
  rad: number,
  kolonne: number,
  verdier: Celleverdi[][],
  maksCeller = MAKS_CELLER_PER_BOLK,
  formater?: Kolonneformat[],
): Promise<void> {
  const bredde = Math.max(0, ...verdier.map((r) => r.length));
  if (bredde === 0) return;
  const tekst: Kolonneformat[] = formater ?? tekstkolonner(verdier).map((t): Kolonneformat => (t ? "tekst" : "standard"));
  const fylt = verdier.map((r) => (r.length === bredde ? r : [...r, ...Array<Celleverdi>(bredde - r.length).fill(null)]));
  let forskyvning = 0;
  for (const bolk of iBolker(fylt, bredde, maksCeller)) {
    await excel.skrivBolk(ark, rad + forskyvning, kolonne, bolk, tekst);
    forskyvning += bolk.length;
  }
}

/** Skriver overskriften på nøkkelkolonnen (B24), men bare i en celle som er tom. Gir true når den ble skrevet. */
export async function skrivNokkelOverskrift(excel: ExcelFlate, ark: string, rad: number, kolonne: number, tekst: string): Promise<boolean> {
  const t = tekst.trim();
  if (t === "") return false;
  const celle = (await excel.lesOmrade({ ark, rad, kolonne, rader: 1, kolonner: 1 }))[0]?.[0] ?? null;
  if (celle !== null) return false;
  await excel.skrivBolk(ark, rad, kolonne, [[t]], ["tekst"]);
  return true;
}

export async function skrivTabell(
  excel: ExcelFlate,
  ark: string,
  rad: number,
  kolonne: number,
  kolonner: string[],
  rader: Celleverdi[][],
  navn: string,
  maksCeller = MAKS_CELLER_PER_BOLK,
  typer?: readonly string[],
): Promise<TabellInfo> {
  const f = forbered(kolonner, typer, rader);
  await skrivOmrade(excel, ark, rad, kolonne, [kolonner, ...f.rader], maksCeller, f.formater);
  return excel.lagTabell({ ark, rad, kolonne, rader: rader.length + 1, kolonner: kolonner.length }, navn);
}

/** Kutter en tekst til høyst `maks` tegn ved et ordskille (mellomrom), så ingen ord kuttes midt i.
 * Er første ord lengre enn `maks`, kuttes det der. */
export function kuttVedOrd(tekst: string, maks: number): string {
  if (tekst.length <= maks) return tekst;
  const skille = tekst.slice(0, maks + 1).lastIndexOf(" ");
  return (skille > 0 ? tekst.slice(0, skille) : tekst.slice(0, maks)).trim();
}

/** Arknavn: høyst 31 tegn, kuttet ved et ordskille, uten tegnene Excel ikke tillater. */
export function arknavn(onsket: string): string {
  const renset = onsket.replace(/[[\]:*?/\\']/g, " ").replace(/\s+/g, " ").trim() || "Datasheet";
  return kuttVedOrd(renset, 31);
}

/** Gjør navnet unikt med « (2)», « (3)» … og kutter ved et ordskille så hele navnet er høyst `maks` tegn. */
export function unikt(onsket: string, finnes: (navn: string) => boolean, maks = 31): string {
  if (!finnes(onsket)) return onsket;
  for (let i = 2; ; i++) {
    const hale = ` (${String(i)})`;
    const navn = kuttVedOrd(onsket, maks - hale.length) + hale;
    if (!finnes(navn)) return navn;
  }
}

/** Tabellnavn: bokstaver, tall og _, starter med bokstav. */
export async function tabellnavn(excel: ExcelFlate, onsket: string): Promise<string> {
  const grunn =
    "DS_" +
    onsket
      .normalize("NFD")
      .replace(/[̀-ͯ]/g, "")
      .replace(/[æÆ]/g, "ae")
      .replace(/[øØ]/g, "o")
      .replace(/[åÅ]/g, "a")
      .replace(/[^A-Za-z0-9]+/g, "_")
      .replace(/^_+|_+$/g, "")
      .slice(0, 40);
  for (let i = 1; ; i++) {
    const navn = i === 1 ? grunn : `${grunn}_${i}`;
    if (!(await excel.tabellnavnFinnes(navn))) return navn;
  }
}
