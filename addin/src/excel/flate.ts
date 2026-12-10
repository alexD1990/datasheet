// Grensesnittet mot Excel. Resten av tillegget kjenner bare dette. To implementasjoner:
// `OfficeExcel` (Office.js, ekte Excel) og `FalskExcel` (i minnet, for tester og nettleservarianten).
//
// Rader og kolonner er 0-baserte. Én skriving (`skrivBolk`) er ett kall til Excel; større områder
// skrives i bolker med `skrivOmrade` i ./skriv.ts.

export type Celleverdi = string | number | boolean | null;

export interface Omrade {
  ark: string;
  rad: number;
  kolonne: number;
  rader: number;
  kolonner: number;
}

export interface Markering extends Omrade {
  /** Verdiene i markeringen, begrenset til den delen av arket som er i bruk. */
  verdier: Celleverdi[][];
}

export interface TabellInfo {
  /** Stabil ID fra Excel; endres ikke når tabellen får nytt navn. */
  id: string;
  navn: string;
  omrade: Omrade;
}

/** Det som trengs for å oppdatere en hentet tabell. Lagres ved tabellen, ikke i cellene. */
export interface TabellMetadata {
  versjon: 1;
  sporringId: number;
  sporringNavn: string;
  parametre: Record<string, unknown>;
  formaal: string | null;
  kjoringId: string;
  /** Tidspunktet for kjøringen, ISO 8601. */
  tid: string;
}

export interface ExcelFlate {
  lesMarkering(): Promise<Markering>;
  lesOmrade(omrade: Omrade): Promise<Celleverdi[][]>;
  /** Skriver verdiene i ett kall. `tekst[k]` sier om kolonne k skal formateres som tekst, så Excel
   * ikke gjør «01019912345» om til et tall. */
  skrivBolk(ark: string, rad: number, kolonne: number, verdier: Celleverdi[][], tekst: boolean[]): Promise<void>;
  /** Setter inn tomme kolonner foran `kolonne`; det som stod der, flyttes til høyre. */
  settInnKolonner(ark: string, kolonne: number, antall: number): Promise<void>;
  /** Merker celler synlig (lys rød bakgrunn), f.eks. ugyldige nøkler. */
  merk(ark: string, celler: readonly { rad: number; kolonne: number }[]): Promise<void>;
  /** Lager et nytt ark med et navn som ligner `onsketNavn` og ikke er brukt, og gir navnet. */
  nyttArk(onsketNavn: string): Promise<string>;
  aktiverArk(ark: string): Promise<void>;
  /** Gjør et område som allerede er skrevet (med overskrift i første rad) til en Excel-tabell. */
  lagTabell(omrade: Omrade, navn: string): Promise<TabellInfo>;
  /** Tabellen markeringen står i, eller null. */
  aktivTabell(): Promise<TabellInfo | null>;
  /** Gjør tabellen om til vanlige celler og tømmer dem. */
  fjernTabell(id: string): Promise<void>;
  tabellnavnFinnes(navn: string): Promise<boolean>;
  lagreMetadata(tabellId: string, metadata: TabellMetadata): Promise<void>;
  lesMetadata(tabellId: string): Promise<TabellMetadata | null>;
  slettMetadata(tabellId: string): Promise<void>;
}

/** Nøkkelen metadata lagres under i arbeidsbokens innstillinger. */
export const metadataNokkel = (tabellId: string): string => `datasheet.tabell.${tabellId}`;

export function tolkMetadata(json: unknown): TabellMetadata | null {
  if (typeof json !== "string") return null;
  try {
    const m = JSON.parse(json) as Partial<TabellMetadata>;
    if (m.versjon !== 1 || typeof m.sporringId !== "number" || typeof m.kjoringId !== "string") return null;
    return m as TabellMetadata;
  } catch {
    return null;
  }
}
