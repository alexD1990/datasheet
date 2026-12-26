// Enkel NO/EN språkstøtte for admin- og analytikergrensesnittet. Norsk er alltid standard.
export type Sprak = "no" | "en";

const LAGER_NOKKEL = "datasheet_sprak";

export function hentSprak(): Sprak {
  try {
    return localStorage.getItem(LAGER_NOKKEL) === "en" ? "en" : "no";
  } catch {
    return "no";
  }
}

export function settSprak(s: Sprak): void {
  try {
    localStorage.setItem(LAGER_NOKKEL, s);
  } catch {
    // Ignorer hvis localStorage er utilgjengelig.
  }
  document.documentElement.lang = s === "en" ? "en" : "nb";
}

const EN_EXACT: Record<string, string> = {
  // Toppbar & navigasjon
  "Databaser": "Databases",
  "Spørringer": "Queries",
  "Til godkjenning": "Pending approval",
  "Logg": "Audit log",
  "Verifisering": "Verification",
  "Statistikk": "Statistics",
  "Avvik": "Alerts",
  "Overvåkede nøkler": "Monitored keys",
  "Styringslogg": "Governance log",
  "← Demo-forside": "← Demo home",
  "Logg ut": "Sign out",
  "Logg inn": "Sign in",
  "Admin og styring": "Admin & Governance",
  "Logg inn med jobbkontoen din.": "Sign in with your work account.",

  // Spørringer
  "Oversikt over publiserte API-berikelser, versjoner til godkjenning og utkast under arbeid.":
    "Overview of published API enrichments, versions awaiting approval, and drafts in progress.",
  "+ Ny spørring": "+ New query",
  "Ny spørring": "New query",
  "Alle domener": "All domains",
  "Alle": "All",
  "Kjører live": "Running live",
  "Utkast": "Drafts",
  "Øvrige": "Other",
  "Publiserte og godkjente spørringer tilgjengelige for saksbehandlere":
    "Published and approved queries available to caseworkers",
  "Venter på gjennomgang og godkjenning fra dataansvarlig (fireøyneprinsippet)":
    "Awaiting review and approval from data steward (four-eyes principle)",
  "Under utvikling og testing — ikke publisert til brukere ennå":
    "In development and testing — not published to users yet",
  "Ingen tilganger ennå": "No access groups yet",
  "Åpne →": "Open →",
  "Uten domene": "No domain",
  "Ingen spørringer funnet": "No queries found",
  "Prøv å endre søkeordet eller velg et annet domene.": "Try changing your search term or selecting another domain.",
  "Ingen publiserte spørringer ennå.": "No published queries yet.",
  "Ingen spørringer venter på godkjenning akkurat nå.": "No queries are awaiting approval right now.",
  "Ingen aktive utkast.": "No active drafts.",
  "Ingen spørringer her.": "No queries here.",
  "Navn": "Name",
  "Domene": "Domain",
  "Status": "Status",
  "Tilganger": "Access",

  // Databaser (Snowflake-utforsker)
  "OBJEKTUTFORSKER": "OBJECT EXPLORER",
  "Ingen databasekoblinger konfigurert.": "No database connections configured.",
  "Ingen treff.": "No matches.",
  "SQL-arbeidsark": "SQL Worksheet",
  "▶ Kjør SQL": "▶ Run SQL",
  "+ Lag ny API-spørring": "+ Create API query",
  "SQL-resultat": "SQL Result",
  "Tabell & Syntetisk forhåndsvisning": "Table & Synthetic Preview",
  "Kjør en SELECT-spørring over for å se resultatet her.": "Run a SELECT query above to see results here.",
  "Velg en tabell i objektutforskeren til venstre for å se kolonner og syntetisk forhåndsvisning.":
    "Select a table in the object explorer on the left to view columns and synthetic preview.",
  "Syntetisk forhåndsvisning (generert fra metadata — leser ingen ekte rader)":
    "Synthetic preview (generated from metadata — reads zero real rows)",
  "Skriv SELECT i arbeidsarket": "Insert SELECT into worksheet",
  "Kolonner og datatyper": "Columns and data types",
  "Kolonne": "Column",
  "Datatype": "Data type",
  "Kan være NULL": "Nullable",
  "Ja": "Yes",
  "Nei": "No",
  "Kjører…": "Running…",
  "Laster…": "Loading…",

  // Til godkjenning
  "Versjoner sendt fra analytiker for gjennomgang. Fireøyneprinsippet hindrer at du godkjenner egne utkast.":
    "Versions submitted by analysts for review. The four-eyes principle prevents approving your own drafts.",
  "Innsendte versjoner": "Submitted versions",
  "Klikk på en spørring for å inspisere SQL, testkjøring og tilgangsgrupper":
    "Click a query to inspect SQL, test run, and access groups",

  // Logg
  "Revisjonslogg": "Audit log",
  "Fullstendig, uforanderlig oppslagslogg over hvem som hentet hvilke data, når og med hvilket formål.":
    "Complete, immutable audit log of who queried what data, when, and for what purpose.",
  "Alle statuser": "All statuses",
  "Med testkjøringer": "Include test runs",
  "Uten testkjøringer": "Exclude test runs",
  "Bare testkjøringer": "Test runs only",
  "Søk": "Search",
  "Eksporter CSV": "Export CSV",
  "Søk og eksport logges i styringsloggen med filteret du brukte.":
    "Searches and exports are logged in the governance log along with your filter.",
  "Søkeresultat": "Search results",
  "Tid": "Time",
  "Bruker": "User",
  "Spørring": "Query",
  "Formål": "Purpose",
  "Parametre": "Parameters",
  "Rader": "Rows",
  "Kjøring": "Run ID",
  "Forrige": "Previous",
  "Neste": "Next",
  "OK": "OK",
  "Avvist": "Denied",
  "Feil": "Error",
  "Tidsavbrudd": "Timeout",
  "Test": "Test",

  // Verifisering
  "Kontrollerer kryptografisk at ingen rader i revisjonsloggen eller styringsloggen er endret, slettet eller satt inn i ettertid.":
    "Cryptographically verifies that no rows in the audit log or governance log have been altered, deleted, or inserted retroactively.",
  "Verifiser kjedene": "Verify chains",
  "Revisjonsloggen": "Audit log chain",
  "Styringsloggen": "Governance log chain",
  "Hel kjede": "Intact chain",
  "Kjeden er hel": "Chain is intact",
  "Periode": "Period",
  "Nøkkel-ID": "Key ID",
  "Siste hash": "Latest hash",
  "Åpen": "Open",
  "Avsluttet": "Closed",
  "Slettet (kontrollpunkt beholdt)": "Deleted (checkpoint retained)",

  // Statistikk
  "Bruksoversikt for de siste tolv ukene. Testkjøringer fra analytikere telles ikke med.":
    "Usage summary for the past twelve weeks. Analyst test runs are excluded.",
  "Vis": "Show",
  "Totalt kjøringer": "Total runs",
  "Vellykkede (OK)": "Successful (OK)",
  "Avviste forsøk": "Denied attempts",
  "Manglende tilgang eller grense": "Missing access or row limit",
  "Tekniske feil": "Technical errors",
  "Tidsavbrudd eller databasefeil": "Timeout or database error",
  "Per spørring": "By query",
  "Mest brukte berikelser": "Most used enrichments",
  "Per bruker": "By user",
  "Aktivitet per saksbehandler": "Activity per caseworker",
  "Per uke": "By week",
  "Utvikling over tid": "Trend over time",
  "Kjøringer": "Runs",
  "Ingen kjøringer i perioden.": "No runs in this period.",

  // Avvik
  "Automatiske regler sjekker hver kjøring for mange oppslag, oppslag utenfor arbeidstid, overvåkede nøkler og mange avviste forsøk.":
    "Automated rules inspect every run for high volume, after-hours lookups, monitored keys, and repeated denied attempts.",
  "Ubehandlede": "Unresolved",
  "Behandlede": "Resolved",
  "Ubehandlede avvik": "Unresolved alerts",
  "Behandlede avvik": "Resolved alerts",
  "Alle avvik": "All alerts",
  "Ubehandlede avvik blokkerer automatisk sletting av tilhørende loggperiode":
    "Unresolved alerts block automatic deletion of the corresponding log period",
  "Regel": "Rule",
  "Alvorlighet": "Severity",
  "Beskrivelse": "Description",
  "Behandling": "Resolution",
  "Høy": "High",
  "Middels": "Medium",
  "Lav": "Low",
  "Behandlet": "Mark resolved",
  "Ikke behandlet": "Unresolved",
  "Ingen avvik i dette utvalget.": "No alerts in this view.",
  "Oppslag på overvåket nøkkel": "Lookup on monitored key",
  "Mange avviste forsøk": "Many denied attempts",
  "Mange oppslag": "High lookup volume",
  "Oppslag utenfor arbeidstid": "After-hours lookup",

  // Overvåkede nøkler
  "Registrer nøkler (f.eks. ansatte eller skjermede personer) som skal varsle automatisk ved oppslag.":
    "Register keys (e.g. employees or protected individuals) that trigger automatic alerts when queried.",
  "Aktive overvåkingslister": "Active watchlists",
  "Oppslag på disse nøklene utløser høyprioritets-avvik": "Lookups on these keys trigger high-severity alerts",
  "Liste": "List",
  "Type": "Type",
  "Nøkler": "Keys",
  "Opprettet": "Created",
  "Slett": "Delete",
  "Ingen lister opprettet ennå.": "No lists created yet.",
  "Legg til nøkler": "Add keys",
  "Lagres kun som HMAC — aldri i klartekst": "Stored only as HMAC — never in plaintext",
  "Nøklene lagres ikke i klartekst, bare som HMAC med loggnøkkelen.":
    "Keys are never stored in plaintext, only as HMAC with the log key.",
  "Legg til": "Add",

  // Styringslogg
  "Hvem som har søkt i, eksportert og verifisert revisjonsloggen. Også denne visningen logges.":
    "Who searched, exported, or verified the audit log. Viewing this page is also logged.",
  "Siste 200 styringshendelser": "Latest 200 governance events",
  "Revisjonsspor for kontroll- og sikkerhetshandlinger": "Audit trail of control and security actions",
  "Handling": "Action",
  "Detaljer": "Details",
  "Søk i logg": "Audit log search",
  "Eksport av logg": "Audit log export",
  "Verifisering av kjede": "Chain verification",
  "Visning av styringslogg": "Governance log view",
};

const PLACEHOLDERS_EN: Record<string, string> = {
  "Søk på navn, beskrivelse eller domene…": "Search by name, description, or domain…",
  "Filtrer skjema eller tabell…": "Filter schema or table…",
  "Bruker eller bruker-ID": "User or user ID",
  "Spørrings-ID": "Query ID",
  "Nøkkel, f.eks. fødselsnummer": "Key, e.g. national ID",
  "Kommentar": "Comment",
  "F.eks. Ansatte": "E.g. Employees",
  "Én nøkkel per linje": "One key per line",
};

function oversettStreng(tekst: string): string | null {
  const trim = tekst.trim();
  if (!trim) return null;
  if (EN_EXACT[trim]) return EN_EXACT[trim];

  let m = /^Innlogget som (.+)$/.exec(trim);
  if (m) return `Signed in as ${m[1]}`;

  m = /^Publisert v(\d+)$/.exec(trim);
  if (m) return `Published v${m[1]}`;

  m = /^v(\d+) til godkjenning$/.exec(trim);
  if (m) return `v${m[1]} pending approval`;

  m = /^Utkast v(\d+)$/.exec(trim);
  if (m) return `Draft v${m[1]}`;

  m = /^(\d+) tilgangsgruppe$/.exec(trim);
  if (m) return `${m[1]} access group`;

  m = /^(\d+) tilgangsgrupper$/.exec(trim);
  if (m) return `${m[1]} access groups`;

  m = /^(\d+) venter$/.exec(trim);
  if (m) return `${m[1]} pending`;

  m = /^(\d+) hendelser$/.exec(trim);
  if (m) return `${m[1]} events`;

  m = /^(\d+) avvik(?: \((\d+) høy\))?$/.exec(trim);
  if (m) return `${m[1]} alerts${m[2] ? ` (${m[2]} high)` : ""}`;

  m = /^Suksessrate: (.+)$/.exec(trim);
  if (m) return `Success rate: ${m[1]}`;

  m = /^(\d+) rader returnert$/.exec(trim);
  if (m) return `${m[1]} rows returned`;

  return null;
}

export function oversettTre(rot: Node): void {
  if (hentSprak() !== "en") return;

  const walker = document.createTreeWalker(rot, NodeFilter.SHOW_TEXT);
  let node: Node | null;
  while ((node = walker.nextNode())) {
    const parent = node.parentElement;
    if (!parent || parent.closest(".sprak-velger") || parent.tagName === "CODE" || parent.tagName === "PRE" || parent.tagName === "TEXTAREA") {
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
    const felt = rot.querySelectorAll<HTMLInputElement | HTMLTextAreaElement>("input[placeholder], textarea[placeholder]");
    felt.forEach((el) => {
      const p = el.getAttribute("placeholder");
      if (p && PLACEHOLDERS_EN[p]) {
        el.setAttribute("placeholder", PLACEHOLDERS_EN[p]);
      }
    });
  }
}

let observator: MutationObserver | null = null;

export function startSprakObservator(rot: HTMLElement): void {
  if (observator) return;
  let kjorer = false;
  observator = new MutationObserver(() => {
    if (kjorer || hentSprak() !== "en") return;
    kjorer = true;
    try {
      oversettTre(rot);
    } finally {
      kjorer = false;
    }
  });
  observator.observe(rot, { childList: true, subtree: true });
}
