// Enkel NO/EN språkstøtte for demo-regnearket (Saksbehandler). Norsk er alltid standard.
export type DemoSprak = "no" | "en";

const LAGER_NOKKEL = "datasheet_sprak";

export function hentDemoSprak(): DemoSprak {
  try {
    return localStorage.getItem(LAGER_NOKKEL) === "en" ? "en" : "no";
  } catch {
    return "no";
  }
}

export function settDemoSprak(s: DemoSprak): void {
  try {
    localStorage.setItem(LAGER_NOKKEL, s);
  } catch {
    // Ignorer hvis localStorage er utilgjengelig.
  }
  document.documentElement.lang = s === "en" ? "en" : "nb";
}

const EN_EXACT: Record<string, string> = {
  "← Forside": "← Home",
  "Hva vil du berike på?": "What key do you want to enrich on?",
  "Spørring": "Query",
  "Velg kolonner å hente": "Select columns to fetch",
  "Alle": "All",
  "Ingen": "None",
  "Formål / saksnummer": "Purpose / case number",
  "(valgfritt i demo)": "(optional in demo)",
  "Berik markerte celler": "Enrich selected cells",
  "Berik merkede celler": "Enrich selected cells",
  "Berik": "Enrich",
  "Beriker…": "Enriching…",
  "Eksempelark:": "Sample sheets:",
  "Bank / Konto": "Bank / Account",
  "Person (relasjoner)": "Person (relations)",
  "Bilverksted": "Auto workshop",
  "Nettbutikk (kunder)": "E-commerce (customers)",
  "Nettbutikk (varer)": "E-commerce (products)",
  "Tøm ark": "Clear sheet",
  "Kontonummer (kontonr)": "Account number (kontonr)",
  "Fødselsnummer (fnr)": "National ID (fnr)",
  "Registreringsnummer (regnr)": "Vehicle reg. no. (regnr)",
  "Kundenummer (kundenr)": "Customer ID (kundenr)",
  "Varenummer (varenr)": "Product SKU (varenr)",
  "Organisasjonsnummer (orgnr)": "Org. number (orgnr)",
  "Høyreklikk → Berik på merkede celler, eller bruk knappen til venstre.":
    "Right-click → Enrich on selected cells, or use the button on the left.",
  "Skriv rett i cellene, dra for å merke flere, Delete for å slette, eller høyreklikk → Berik.":
    "Type directly in cells, drag to select multiple, Delete to clear, or right-click → Enrich.",
};

const PLACEHOLDERS_EN: Record<string, string> = {
  "F.eks. Sak 2026-104": "E.g. Case 2026-104",
};

function oversettStreng(tekst: string): string | null {
  const trim = tekst.trim();
  if (!trim) return null;
  if (EN_EXACT[trim]) return EN_EXACT[trim];

  let m = /^Berik \((\d+) kolonne(r)?\)$/.exec(trim);
  if (m) return `Enrich (${m[1]} column${m[2] ? "s" : ""})`;

  m = /^Hentet (\d+) rader(?: med (\d+) kolonner)?\.$/.exec(trim);
  if (m) return `Fetched ${m[1]} rows${m[2] ? ` (${m[2]} columns)` : ""}.`;

  return null;
}

export function oversettDemoTre(rot: Node): void {
  if (hentDemoSprak() !== "en") return;

  const walker = document.createTreeWalker(rot, NodeFilter.SHOW_TEXT);
  let node: Node | null;
  while ((node = walker.nextNode())) {
    const parent = node.parentElement;
    if (!parent || parent.closest(".sprak-velger") || parent.closest("tbody")) {
      continue;
    }
    const orig = node.nodeValue ?? "";
    const en = oversettStreng(orig);
    if (en) {
      const lead = /^\s*/.exec(orig)?.[0] ?? "";
      const trail = /\s*$/.exec(orig)?.[0] ?? "";
      node.nodeValue = `${lead}${en}${trail}`;
    }
  }

  if (rot instanceof Element) {
    rot.querySelectorAll<HTMLInputElement>("input[placeholder]").forEach((el) => {
      const p = el.getAttribute("placeholder");
      if (p && PLACEHOLDERS_EN[p]) el.setAttribute("placeholder", PLACEHOLDERS_EN[p]);
    });
  }
}

let observator: MutationObserver | null = null;

export function startDemoSprakObservator(rot: HTMLElement): void {
  if (observator) return;
  let kjorer = false;
  observator = new MutationObserver(() => {
    if (kjorer || hentDemoSprak() !== "en") return;
    kjorer = true;
    try {
      oversettDemoTre(rot);
    } finally {
      kjorer = false;
    }
  });
  observator.observe(rot, { childList: true, subtree: true });
}
