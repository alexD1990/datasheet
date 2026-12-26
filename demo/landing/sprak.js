(function () {
  const KEY = "datasheet_sprak";
  const getLang = () => (localStorage.getItem(KEY) === "en" ? "en" : "no");

  const EN = {
    "Velg rolle": "Choose role",
    "Slik virker det": "How it works",
    "Bransjedatabaser": "Industry databases",
    "DEMO · SYNTETISKE DATA": "DEMO · SYNTHETIC DATA",
    "Interaktiv demonstrasjon": "Interactive demonstration",
    "Svar fra datavarehuset, rett i Excel.": "Answers from your data warehouse, straight into Excel.",
    "Saksbehandlere markerer en kolonne, velger hvilke felt de trenger og beriker arket på sekunder — uten SQL og uten databasetilgang. Analytikere skriver spørringene, dataansvarlige godkjenner, og hver kjøring logges.":
      "Caseworkers select a column, pick the fields they need, and enrich their sheet in seconds — with no SQL and no database access. Analysts write the queries, data stewards approve them, and every run is audited.",
    "Prøv som saksbehandler →": "Try as caseworker →",
    "Se alle tre roller": "View all three roles",
    "Ingen innlogging eller Excel-lisens kreves i demoen.": "No login or Excel license required in this demo.",
    "Høyreklikk → Berik": "Right-click → Enrich",
    "Regnr": "Reg. No.",
    "Merke": "Make",
    "Modell": "Model",
    "EU-frist": "Inspection due",
    "Beriket 4 av 4 nøkler": "Enriched 4 of 4 keys",
    "regnr · 3 kolonner": "regnr · 3 columns",
    "Velg en rolle å teste": "Choose a role to try",
    "Hver rolle åpner nøyaktig den flaten brukeren ser i drift — med ett klikk og uten passord.":
      "Each role opens the exact interface the user sees in production — in one click, with no password.",
    "01 / REGNEARK": "01 / SPREADSHEET",
    "Saksbehandler": "Caseworker",
    "Ser kun regnearket og berikelsesmenyen — ingen SQL, ingen tabeller.":
      "Sees only the spreadsheet and enrichment menu — no SQL, no database tables.",
    "5 ferdige eksempelark på tvers av bransjer": "5 ready-made sample sheets across industries",
    "Velg nøkkeltype og huk av kolonnene du vil hente": "Pick a key type and check the columns to fetch",
    "Dra-markering, direkte redigering og høyreklikk → Berik": "Drag-select, inline editing, and right-click → Enrich",
    "Åpne som saksbehandler →": "Open as caseworker →",
    "02 / SQL & DATABASER": "02 / SQL & DATABASES",
    "Analytiker": "Analyst",
    "Utforsker databaser, tester SQL-spørringer og sender utkast til godkjenning.":
      "Explores databases, tests SQL queries, and submits drafts for approval.",
    "Åpne skjemaer per bransje og se alle tabeller og kolonner": "Browse schemas by industry and inspect all tables and columns",
    "Syntetisk forhåndsvisning generert fra metadata — leser ingen ekte rader": "Synthetic preview generated from metadata — reads zero real rows",
    "Live SQL-testkjøring kontrollert av sqlglot": "Live SQL test execution validated by sqlglot",
    "Åpne som analytiker →": "Open as analyst →",
    "03 / STYRING & LOGG": "03 / GOVERNANCE & AUDIT",
    "Admin / Dataansvarlig": "Admin / Data Steward",
    "Full oversikt over databaser, godkjenning, gruppetilganger og revisjonsspor.":
      "Full oversight of databases, approvals, group access, and audit trails.",
    "Godkjenn spørringer og styr tilganger, radgrenser og formålskrav": "Approve queries and manage access, row limits, and purpose rules",
    "Søk og eksporter revisjonsloggen med hash-kjedeverifisering": "Search and export the audit log with hash-chain verification",
    "Behandle avvik, overvåkede nøkler og bruksstatistikk": "Review alerts, monitored keys, and usage statistics",
    "Åpne som admin →": "Open as admin →",
    "Slik henger Datasheet sammen": "How Datasheet fits together",
    "API-et kjører i kundens egen sikre sone ved siden av datavarehuset. Databasekoblingen forlater aldri sonen.":
      "The API runs inside the customer's secure zone next to the data warehouse. Database credentials never leave the zone.",
    "Laptop": "Laptop",
    "Excel-tillegg": "Excel Add-in",
    "Sender kun nøkler og formål til godkjente spørringer.": "Sends only keys and purpose to pre-approved queries.",
    "Sikker sone": "Secure zone",
    "Kontrollerer tilgang, validerer SQL med sqlglot og skriver til hash-kjedet revisjonslogg.":
      "Enforces access control, validates SQL with sqlglot, and writes to a hash-chained audit log.",
    "Kun lesing": "Read-only",
    "Datavarehus": "Data Warehouse",
    "Tjenestekonto med lesetilgang kun til godkjente views i Postgres eller Databricks.":
      "Service account with read-only access to approved views in Postgres or Databricks.",
    "Tilgang til spørring, ikke tabell": "Access to queries, not tables",
    "Saksbehandler får aldri direkte databasetilgang — kun svar fra forhåndsgodkjente spørringer med faste radgrenser.":
      "Caseworkers never get direct database access — only results from pre-approved queries with strict row limits.",
    "Fireøyneprinsippet": "Four-eyes principle",
    "Analytikeren skriver og testkjører utkastet. Dataansvarlig godkjenner før publisering; ingen kan godkjenne egen kode.":
      "The analyst writes and tests the draft. The data steward approves before publishing; no one can approve their own code.",
    "Revisjonsspor uten resultatdata": "Audit trail without result data",
    "Hver kjøring logges i en manipulasjonssikker hash-kjede i kalendermåneder med bruker, tid og formål — aldri selve svardataene.":
      "Every run is logged in a tamper-evident hash chain grouped by calendar month with user, timestamp, and purpose — never the returned data.",
    "Fire bransjedatabaser klare i demoen": "Four industry databases ready in the demo",
    "Alle data er syntetiske og dekker seks ulike nøkkeltyper for berikelse og SQL-utforsking.":
      "All data is synthetic and covers six key types for enrichment and SQL exploration.",
    "Bransje (skjema)": "Industry (schema)",
    "Nøkkeltyper": "Key types",
    "Tabeller og eksempler": "Tables and examples",
    "Offentlig / AML": "Public sector / AML",
    "Personer, virksomheter, roller, familie og nettverkskoblinger på tvers av styrer og eierskap.":
      "Individuals, companies, roles, family relations, and network links across boards and ownership.",
    "Bilverksted": "Auto workshop",
    "Kjøretøydata, EU-frist, kilometerstand, eierhistorikk, verkstedordre og forsikringsskader.":
      "Vehicle data, inspection due date, mileage, owner history, service orders, and insurance claims.",
    "Nettbutikk": "E-commerce",
    "Kundesegment, lojalitetsnivå, ordrehistorikk, lagerstatus, leverandør og returer.":
      "Customer segments, loyalty tiers, order history, inventory status, suppliers, and returns.",
    "Bank og kreditt": "Banking & credit",
    "Utlånsengasjement, pantesikkerhet, 90-dagers transaksjonsoppsummering og risikoscore.":
      "Loan exposure, collateral, 90-day transaction summaries, and risk scores.",
    "Datasheet Demo · Selvhostet kjerne med 100 % syntetiske data":
      "Datasheet Demo · Self-hosted core with 100% synthetic data",
    "Samme API, SQL-kontroll og revisjonslogg som produksjonsversjonen":
      "Same API, SQL validation, and audit log as production",
  };

  const originals = new WeakMap();

  function norm(s) {
    return s.replace(/\s+/g, " ").trim();
  }

  function applyLang(lang) {
    document.documentElement.lang = lang === "en" ? "en" : "nb";
    document.title = lang === "en" ? "Datasheet — Interactive Demo" : "Datasheet – Interaktiv demo";

    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    let node;
    while ((node = walker.nextNode())) {
      if (node.parentElement && node.parentElement.closest(".lang-switch")) continue;
      if (!originals.has(node)) {
        originals.set(node, node.nodeValue || "");
      }
      const orig = originals.get(node);
      if (lang === "no") {
        node.nodeValue = orig;
      } else {
        const key = norm(orig);
        if (EN[key]) {
          const lead = orig.match(/^\s*/)[0];
          const trail = orig.match(/\s*$/)[0];
          node.nodeValue = lead + EN[key] + trail;
        }
      }
    }

    document.querySelectorAll(".lang-switch button").forEach((btn) => {
      const active = btn.getAttribute("data-lang") === lang;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-pressed", String(active));
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    document.querySelectorAll(".lang-switch button").forEach((btn) => {
      btn.addEventListener("click", () => {
        const lang = btn.getAttribute("data-lang") === "en" ? "en" : "no";
        localStorage.setItem(KEY, lang);
        applyLang(lang);
      });
    });
    applyLang(getLang());
  });
})();
