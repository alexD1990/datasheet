// Felles skriving som bygger på ExcelFlate: områder og tabeller i bolker, gyldige navn.
import { MAKS_CELLER_PER_BOLK, iBolker } from "../bolker";
import type { Celleverdi, ExcelFlate, TabellInfo } from "./flate";

/** En kolonne formateres som tekst hvis den har minst én tekstverdi (nøkler, koder, datoer). */
export function tekstkolonner(rader: readonly Celleverdi[][]): boolean[] {
  const antall = Math.max(0, ...rader.map((r) => r.length));
  return Array.from({ length: antall }, (_, k) => rader.some((r) => typeof r[k] === "string"));
}

export async function skrivOmrade(
  excel: ExcelFlate,
  ark: string,
  rad: number,
  kolonne: number,
  verdier: Celleverdi[][],
  maksCeller = MAKS_CELLER_PER_BOLK,
): Promise<void> {
  const bredde = Math.max(0, ...verdier.map((r) => r.length));
  if (bredde === 0) return;
  const tekst = tekstkolonner(verdier);
  const fylt = verdier.map((r) => (r.length === bredde ? r : [...r, ...Array<Celleverdi>(bredde - r.length).fill(null)]));
  let forskyvning = 0;
  for (const bolk of iBolker(fylt, bredde, maksCeller)) {
    await excel.skrivBolk(ark, rad + forskyvning, kolonne, bolk, tekst);
    forskyvning += bolk.length;
  }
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
): Promise<TabellInfo> {
  await skrivOmrade(excel, ark, rad, kolonne, [kolonner, ...rader], maksCeller);
  return excel.lagTabell({ ark, rad, kolonne, rader: rader.length + 1, kolonner: kolonner.length }, navn);
}

/** Arknavn: høyst 31 tegn, uten tegnene Excel ikke tillater. */
export function arknavn(onsket: string): string {
  const renset = onsket.replace(/[[\]:*?/\\']/g, " ").replace(/\s+/g, " ").trim() || "Datasheet";
  return renset.slice(0, 31).trim();
}

export function unikt(onsket: string, finnes: (navn: string) => boolean, maks = 31): string {
  if (!finnes(onsket)) return onsket;
  for (let i = 2; ; i++) {
    const hale = ` (${i})`;
    const navn = onsket.slice(0, maks - hale.length).trim() + hale;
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
