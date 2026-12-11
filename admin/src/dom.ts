// Små DOM-hjelpere. All tekst settes som tekst (textContent), aldri som HTML, så SQL, navn og
// verdier fra loggen kan ikke bli til markup.

export type Barn = Node | string | number | null | undefined | false | Barn[];
type Attr = string | number | boolean | null | undefined | ((e: Event) => void);

export function h<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  attr: Record<string, Attr> = {},
  ...barn: Barn[]
): HTMLElementTagNameMap[K] {
  const el = document.createElement(tag);
  for (const [navn, verdi] of Object.entries(attr)) {
    if (verdi === null || verdi === undefined || verdi === false) continue;
    if (typeof verdi === "function") {
      el.addEventListener(navn.replace(/^on/, ""), verdi);
    } else if (verdi === true) {
      el.setAttribute(navn, "");
    } else if (navn === "value" && "value" in el) {
      (el as HTMLInputElement).value = String(verdi);
    } else {
      el.setAttribute(navn, String(verdi));
    }
  }
  leggTil(el, barn);
  return el;
}

function leggTil(el: Node, barn: Barn[]): void {
  for (const b of barn) {
    if (b === null || b === undefined || b === false) continue;
    if (Array.isArray(b)) leggTil(el, b);
    else el.appendChild(typeof b === "string" || typeof b === "number" ? document.createTextNode(String(b)) : b);
  }
}

export function erstatt(el: Element, ...barn: Barn[]): void {
  el.replaceChildren();
  leggTil(el, barn);
}

/** Dato og klokkeslett på norsk, i nettleserens tidssone. */
export function tid(iso: string | null | undefined): string {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString("nb-NO", { dateStyle: "short", timeStyle: "short" });
}

/** Viser et navn med ID-en ved siden av (B: ingen oppslag mot katalogtjenester). Brukes for grupper,
 * der ID-en (AD-gruppen) er det dataansvarlig må kjenne igjen. */
export function navnOgId(navn: string, id: string): string {
  return navn && navn !== id ? `${navn} (${id})` : id;
}

/** Navnet på en bruker i en liste. ID-en står som verktøytips, så listene er lette å lese. Mangler
 * navnet, vises ID-en. */
export function brukernavn(navn: string | null | undefined, id: string | null | undefined): HTMLElement {
  const tekst = navn || id || "";
  const el = h("span", { class: "bruker" }, tekst);
  if (id && id !== tekst) el.title = `Bruker-ID: ${id}`;
  return el;
}

/** «1 kjøring», «2 kjøringer». Tallet står først. */
export function antall(n: number, entall: string, flertall: string): string {
  return `${String(n)} ${n === 1 ? entall : flertall}`;
}

/** En verdi fra loggen som tekst. Tom verdi (null) vises som «–», ikke som «null». */
export function visVerdi(v: unknown): string {
  if (v === null || v === undefined || v === "") return "–";
  if (Array.isArray(v)) return v.length === 0 ? "–" : v.map(visVerdi).join("|");
  if (typeof v === "string") return v;
  if (typeof v === "number" || typeof v === "boolean") return String(v);
  return JSON.stringify(v);
}

export const STATUSNAVN: Record<string, string> = {
  utkast: "Utkast",
  til_godkjenning: "Til godkjenning",
  publisert: "Publisert",
  avvist: "Avvist",
  trukket: "Trukket",
  erstattet: "Erstattet",
  ok: "OK",
  feil: "Feil",
  tidsavbrudd: "Tidsavbrudd",
};

export const HENDELSESNAVN: Record<string, string> = {
  sendt: "Sendt til godkjenning",
  trukket_tilbake: "Trukket tilbake av analytiker",
  godkjent: "Godkjent",
  avvist: "Avvist",
  trukket: "Trukket",
};

export const HANDLINGSNAVN: Record<string, string> = {
  logg_sok: "Søk i loggen",
  logg_eksport: "Eksport av loggen",
  logg_verifisering: "Verifisering av kjeden",
  statistikk: "Statistikk",
  avvik_sok: "Så på avvik",
  avvik_behandlet: "Behandlet avvik",
  styringslogg_sok: "Så i styringsloggen",
  overvaket_endret: "Endret overvåkede nøkler",
};

export const REGELNAVN: Record<string, string> = {
  utenfor_arbeidstid: "Utenfor arbeidstid",
  mange_oppslag: "Mange oppslag",
  overvaket_nokkel: "Overvåket nøkkel",
  mange_avviste: "Mange avviste forsøk",
};
