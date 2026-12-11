// En falsk arbeidsbok i minnet med samme grensesnitt som Excel. Brukes av testene og av
// nettleservarianten (nettleser.html), som viser arbeidsboken som HTML.
import { erstattMerknader } from "./merknader";
import { celleadresse } from "../bolker";
import {
  metadataNokkel,
  tolkMetadata,
  type Celleverdi,
  type ExcelFlate,
  type Kolonneformat,
  type Markering,
  type Merknad,
  type Merknadsutfall,
  type Omrade,
  type TabellInfo,
  type TabellMetadata,
} from "./flate";
import { unikt } from "./skriv";

export interface FalskCelle {
  verdi: Celleverdi;
  format: Kolonneformat;
  merket: boolean;
  merknad?: string;
}

/** Excel-dagnummer til «dd.mm.åååå» (og klokkeslett for tidspunkt), slik Excel viser det. */
function visDagnummer(n: number, format: Kolonneformat): string {
  const d = new Date(Date.UTC(1899, 11, 30) + Math.round(n * 86_400_000));
  const to = (x: number): string => String(x).padStart(2, "0");
  const dato = `${to(d.getUTCDate())}.${to(d.getUTCMonth() + 1)}.${String(d.getUTCFullYear())}`;
  return format === "tidspunkt" ? `${dato} ${to(d.getUTCHours())}:${to(d.getUTCMinutes())}` : dato;
}

export class FalskArk {
  readonly celler = new Map<string, FalskCelle>();
  constructor(public navn: string) {}

  hent(rad: number, kolonne: number): FalskCelle | undefined {
    return this.celler.get(`${rad},${kolonne}`);
  }

  verdi(rad: number, kolonne: number): Celleverdi {
    return this.hent(rad, kolonne)?.verdi ?? null;
  }

  /** Verdien slik Excel viser den: datoer som dd.mm.åååå. */
  vist(rad: number, kolonne: number): string {
    const c = this.hent(rad, kolonne);
    if (c?.verdi === null || c?.verdi === undefined) return "";
    if (typeof c.verdi === "number" && (c.format === "dato" || c.format === "tidspunkt")) return visDagnummer(c.verdi, c.format);
    return String(c.verdi);
  }

  sett(rad: number, kolonne: number, verdi: Celleverdi, format: Kolonneformat = "standard"): void {
    const gammel = this.hent(rad, kolonne);
    // Som Excel: uten tekstformat blir en tekst med bare sifre et tall (og ledende nuller forsvinner).
    const lagret = format !== "tekst" && typeof verdi === "string" && /^-?\d+(\.\d+)?$/.test(verdi) ? Number(verdi) : verdi;
    if (lagret === null || lagret === "") {
      // Som Excel: å tømme innholdet (Delete) fjerner ikke merknaden i cellen.
      if (gammel?.merket || gammel?.merknad) this.celler.set(`${rad},${kolonne}`, { ...gammel, verdi: null });
      else this.celler.delete(`${rad},${kolonne}`);
      return;
    }
    this.celler.set(`${rad},${kolonne}`, { verdi: lagret, format, merket: gammel?.merket ?? false, ...(gammel?.merknad ? { merknad: gammel.merknad } : {}) });
  }

  /** Antall rader og kolonner i bruk (fra A1). */
  storrelse(): { rader: number; kolonner: number } {
    let rader = 0;
    let kolonner = 0;
    for (const n of this.celler.keys()) {
      const [r, k] = n.split(",").map(Number);
      rader = Math.max(rader, (r ?? 0) + 1);
      kolonner = Math.max(kolonner, (k ?? 0) + 1);
    }
    return { rader, kolonner };
  }
}

type FalskTabell = TabellInfo;

export class FalskExcel implements ExcelFlate {
  readonly ark: FalskArk[] = [new FalskArk("Ark1")];
  readonly tabeller = new Map<string, FalskTabell>();
  readonly innstillinger = new Map<string, string>();
  /** Antall celler i hver skriving, så testene kan se at store svar skrives i bolker. */
  readonly skrivinger: number[] = [];
  aktivt = "Ark1";
  markering: Omrade = { ark: "Ark1", rad: 0, kolonne: 0, rader: 1, kolonner: 1 };
  private nesteId = 1;
  private lyttere: (() => void)[] = [];
  private markeringslyttere = new Set<() => void>();

  /** Kalles etter hver endring (nettleservarianten tegner arbeidsboken på nytt). */
  vedEndring(lytter: () => void): void {
    this.lyttere.push(lytter);
  }

  private endret(): void {
    for (const l of this.lyttere) l();
  }

  finnArk(navn: string): FalskArk {
    const a = this.ark.find((x) => x.navn === navn);
    if (!a) throw new Error(`arket ${navn} finnes ikke`);
    return a;
  }

  /** Markerer et område på det aktive arket, f.eks. «A1:A6». */
  marker(omrade: Omrade): void {
    this.markering = omrade;
    this.aktivt = omrade.ark;
    this.endret();
    this.markeringEndret();
  }

  private markeringEndret(): void {
    for (const l of this.markeringslyttere) l();
  }

  vedMarkeringEndret(lytter: () => void): Promise<() => void> {
    this.markeringslyttere.add(lytter);
    return Promise.resolve(() => {
      this.markeringslyttere.delete(lytter);
    });
  }

  settInnRad(ark: string, rad: number): Promise<void> {
    const a = this.finnArk(ark);
    const flyttes = [...a.celler.entries()].filter(([n]) => Number(n.split(",")[0]) >= rad);
    for (const [n] of flyttes) a.celler.delete(n);
    for (const [n, c] of flyttes) {
      const [r, k] = n.split(",").map(Number);
      a.celler.set(`${(r ?? 0) + 1},${k ?? 0}`, c);
    }
    for (const t of this.tabeller.values()) {
      if (t.omrade.ark !== ark) continue;
      if (t.omrade.rad >= rad) t.omrade = { ...t.omrade, rad: t.omrade.rad + 1 };
      else if (rad < t.omrade.rad + t.omrade.rader) t.omrade = { ...t.omrade, rader: t.omrade.rader + 1 };
    }
    this.endret();
    return Promise.resolve();
  }

  /** Celler (`rad,kolonne`) der merknaden ikke kan slettes eller legges; for å prøve feilveien. */
  readonly merknadFeil = new Set<string>();

  /** Som Excel: å legge en merknad i en celle som har en fra før, feiler. Derfor slettes den gamle først. */
  async leggMerknader(ark: string, merknader: readonly Merknad[]): Promise<Merknadsutfall> {
    const a = this.finnArk(ark);
    const nokkel = (m: Merknad): string => `${m.rad},${m.kolonne}`;
    const ut = await erstattMerknader(merknader, {
      slett: (m) => {
        if (this.merknadFeil.has(nokkel(m))) return Promise.reject(new Error("kan ikke slettes"));
        const c = a.hent(m.rad, m.kolonne);
        if (c?.merknad !== undefined) {
          if (c.verdi === null && !c.merket) a.celler.delete(nokkel(m));
          else a.celler.set(nokkel(m), { verdi: c.verdi, format: c.format, merket: c.merket });
        }
        return Promise.resolve();
      },
      legg: (m) => {
        const c = a.hent(m.rad, m.kolonne);
        if (c?.merknad !== undefined || this.merknadFeil.has(nokkel(m))) return Promise.reject(new Error("cellen har en merknad fra før"));
        a.celler.set(nokkel(m), { verdi: c?.verdi ?? null, format: c?.format ?? "standard", merket: c?.merket ?? false, merknad: m.tekst });
        return Promise.resolve();
      },
    });
    this.endret();
    return ut;
  }

  /** Skriver verdier som brukeren ville (ikke en del av ExcelFlate). */
  fyll(ark: string, rad: number, kolonne: number, verdier: Celleverdi[][]): void {
    const a = this.finnArk(ark);
    verdier.forEach((r, i) => {
      r.forEach((v, k) => {
        a.sett(rad + i, kolonne + k, v);
      });
    });
    // Som Excel: det som limes inn rett under en tabell, blir en del av tabellen (autoutvidelse).
    for (const t of this.tabeller.values()) {
      const o = t.omrade;
      const bredde = Math.max(0, ...verdier.map((r) => r.length));
      const overlapper = o.ark === ark && kolonne < o.kolonne + o.kolonner && kolonne + bredde > o.kolonne;
      if (overlapper && rad === o.rad + o.rader) t.omrade = { ...o, rader: o.rader + verdier.length };
    }
    this.endret();
  }

  lesMarkering(): Promise<Markering> {
    const m = this.markering;
    const { rader, kolonner } = this.finnArk(m.ark).storrelse();
    // Som Excel med hele kolonner markert: begrens til området som er i bruk.
    const synlig = {
      ...m,
      rader: Math.max(1, Math.min(m.rader, rader - m.rad)),
      kolonner: Math.max(1, Math.min(m.kolonner, kolonner - m.kolonne)),
    };
    return this.lesOmrade(synlig).then((verdier) => ({ ...synlig, verdier }));
  }

  markeringsadresse(): Promise<string> {
    const m = this.markering;
    return Promise.resolve(`${m.ark}!${FalskExcel.adresse(m.rad, m.kolonne)}:${FalskExcel.adresse(m.rad + m.rader - 1, m.kolonne + m.kolonner - 1)}`);
  }

  lesOmrade(o: Omrade): Promise<Celleverdi[][]> {
    const a = this.finnArk(o.ark);
    return Promise.resolve(
      Array.from({ length: o.rader }, (_, r) => Array.from({ length: o.kolonner }, (_, k) => a.verdi(o.rad + r, o.kolonne + k))),
    );
  }

  skrivBolk(ark: string, rad: number, kolonne: number, verdier: Celleverdi[][], formater: Kolonneformat[]): Promise<void> {
    const a = this.finnArk(ark);
    this.skrivinger.push(verdier.reduce((s, r) => s + r.length, 0));
    verdier.forEach((r, i) => {
      r.forEach((v, k) => {
        a.sett(rad + i, kolonne + k, v, formater[k] ?? "standard");
      });
    });
    this.endret();
    return Promise.resolve();
  }

  settInnKolonner(ark: string, kolonne: number, antall: number): Promise<void> {
    const a = this.finnArk(ark);
    const flyttes = [...a.celler.entries()].filter(([n]) => Number(n.split(",")[1]) >= kolonne);
    for (const [n] of flyttes) a.celler.delete(n);
    for (const [n, c] of flyttes) {
      const [r, k] = n.split(",").map(Number);
      a.celler.set(`${r ?? 0},${(k ?? 0) + antall}`, c);
    }
    for (const t of this.tabeller.values()) {
      if (t.omrade.ark === ark && t.omrade.kolonne >= kolonne) t.omrade = { ...t.omrade, kolonne: t.omrade.kolonne + antall };
    }
    this.endret();
    return Promise.resolve();
  }

  merk(ark: string, celler: readonly { rad: number; kolonne: number }[]): Promise<void> {
    const a = this.finnArk(ark);
    for (const { rad, kolonne } of celler) {
      const c = a.hent(rad, kolonne);
      a.celler.set(`${rad},${kolonne}`, { verdi: c?.verdi ?? null, format: c?.format ?? "standard", merket: true, ...(c?.merknad ? { merknad: c.merknad } : {}) });
    }
    this.endret();
    return Promise.resolve();
  }

  nyttArk(onsketNavn: string): Promise<string> {
    const navn = unikt(onsketNavn, (n) => this.ark.some((a) => a.navn.toLowerCase() === n.toLowerCase()));
    this.ark.push(new FalskArk(navn));
    this.endret();
    return Promise.resolve(navn);
  }

  aktiverArk(ark: string): Promise<void> {
    this.finnArk(ark);
    this.aktivt = ark;
    this.markering = { ark, rad: 0, kolonne: 0, rader: 1, kolonner: 1 };
    this.endret();
    this.markeringEndret();
    return Promise.resolve();
  }

  lagTabell(omrade: Omrade, navn: string): Promise<TabellInfo> {
    const t: FalskTabell = { id: `{FALSK-${this.nesteId++}}`, navn, omrade };
    this.tabeller.set(t.id, t);
    this.endret();
    return Promise.resolve({ ...t });
  }

  aktivTabell(): Promise<TabellInfo | null> {
    const m = this.markering;
    for (const t of this.tabeller.values()) {
      const o = t.omrade;
      if (o.ark === m.ark && m.rad >= o.rad && m.rad < o.rad + o.rader && m.kolonne >= o.kolonne && m.kolonne < o.kolonne + o.kolonner) {
        return Promise.resolve({ ...t });
      }
    }
    return Promise.resolve(null);
  }

  fjernTabell(id: string): Promise<void> {
    const t = this.tabeller.get(id);
    if (!t) throw new Error(`tabellen ${id} finnes ikke`);
    const a = this.finnArk(t.omrade.ark);
    for (let r = 0; r < t.omrade.rader; r++) for (let k = 0; k < t.omrade.kolonner; k++) a.celler.delete(`${t.omrade.rad + r},${t.omrade.kolonne + k}`);
    this.tabeller.delete(id);
    this.endret();
    return Promise.resolve();
  }

  tabellnavnFinnes(navn: string): Promise<boolean> {
    return Promise.resolve([...this.tabeller.values()].some((t) => t.navn.toLowerCase() === navn.toLowerCase()));
  }

  lagreMetadata(tabellId: string, metadata: TabellMetadata): Promise<void> {
    this.innstillinger.set(metadataNokkel(tabellId), JSON.stringify(metadata));
    return Promise.resolve();
  }

  lesMetadata(tabellId: string): Promise<TabellMetadata | null> {
    return Promise.resolve(tolkMetadata(this.innstillinger.get(metadataNokkel(tabellId))));
  }

  slettMetadata(tabellId: string): Promise<void> {
    this.innstillinger.delete(metadataNokkel(tabellId));
    return Promise.resolve();
  }

  /** «A1» for en celle, til visning. */
  static adresse(rad: number, kolonne: number): string {
    return celleadresse(rad, kolonne);
  }
}
