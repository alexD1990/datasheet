// Databaseutforsker for analytiker og admin (D5):
// Viser hovedgrupper (skjemaer/bransjer), tabeller, kolonner, syntetisk forhåndsvisning
// (uten å lese ekte rader) og live SQL-testkjøring mot datavarehuset.
import type { Kobling } from "../api";
import { erstatt, h } from "../dom";
import { forsok, type Kontekst } from "../kontekst";

interface KolonneInfo {
  navn: string;
  datatype: string;
  kan_vaere_null: boolean;
}

interface TabellInfo {
  navn: string;
  type: string;
  kolonner: KolonneInfo[];
}

interface SkjemaInfo {
  skjema: string;
  beskrivelse: string;
  tabeller: TabellInfo[];
}

interface SyntetiskPreview {
  skjema: string;
  tabell: string;
  syntetisk: boolean;
  merknad: string;
  kolonner: string[];
  rader: unknown[][];
}

interface SqlTestSvar {
  kolonner: string[];
  rader: unknown[][];
  avkortet: boolean;
  antall_rader: number;
}

const BRANSJENAVN: Record<string, string> = {
  offentlig: "Offentlig etat / AML",
  bilverksted: "Bilverksted og kjøretøy",
  nettbutikk: "Nettbutikk og logistikk",
  bank_kreditt: "Bank og kreditt",
  datasheet: "Standard demo (Datasheet)",
};

function celleTekst(v: unknown): string {
  if (v === null || v === undefined) return "";
  if (typeof v === "string" || typeof v === "number" || typeof v === "boolean") return String(v);
  return JSON.stringify(v);
}

function resultatTabell(kolonner: string[], rader: unknown[][], testid: string): HTMLElement {
  return h("div", { class: "rull" },
    h("table", { class: "tabell kompakt", "data-testid": testid },
      h("thead", {}, h("tr", {}, kolonner.map((k) => h("th", {}, k)))),
      h("tbody", {}, rader.map((rad) =>
        h("tr", {}, rad.map((v) => h("td", {}, celleTekst(v)))),
      )),
    ),
  );
}

export async function databaseside(k: Kontekst, el: HTMLElement): Promise<void> {
  const koblinger = await k.api.get<Kobling[]>("/admin/koblinger");
  const forste = koblinger[0];
  if (!forste) {
    erstatt(el, h("h1", {}, "Databaser"), h("p", { class: "dempet" }, "Ingen databasekoblinger er satt opp ennå."));
    return;
  }

  let valgtKobling = forste.id;
  const gruppeBoks = h("div", { "data-testid": "database-grupper" });
  const detaljBoks = h("div", { "data-testid": "database-detalj" });
  const sqlInput = h("textarea", {
    rows: "6",
    style: "width:100%;font-family:monospace;padding:0.6rem;",
    placeholder: "SELECT * FROM bilverksted.kjoretoy LIMIT 10",
    "data-testid": "sql-test-input",
  });
  const sqlResultat = h("div", { "data-testid": "sql-test-resultat" });

  const kjorTest = async (): Promise<void> => {
    const sql = sqlInput.value.trim();
    if (!sql) return;
    await forsok(k, async () => {
      const svar = await k.api.post<SqlTestSvar>("/admin/sql-test", {
        kobling_id: valgtKobling,
        sql,
        parametre: {},
      });
      erstatt(
        sqlResultat,
        h("p", { class: "dempet" }, `${String(svar.antall_rader)} rader returnert${svar.avkortet ? " (avkortet til testgrense)" : ""}.`),
        resultatTabell(svar.kolonner, svar.rader, "sql-test-tabell"),
      );
    });
  };

  const visTabell = async (skjema: string, tabell: TabellInfo): Promise<void> => {
    await forsok(k, async () => {
      const preview = await k.api.get<SyntetiskPreview>(
        `/admin/koblinger/${String(valgtKobling)}/forhandsvisning?skjema=${encodeURIComponent(skjema)}&tabell=${encodeURIComponent(tabell.navn)}`,
      );
      const eksempelSql = `SELECT ${tabell.kolonner.slice(0, 6).map((c) => c.navn).join(", ")}\nFROM ${skjema}.${tabell.navn}\nLIMIT 10`;
      erstatt(
        detaljBoks,
        h("section", { class: "kort" },
          h("h2", {}, `${skjema}.${tabell.navn}`),
          h("p", { class: "dempet" }, preview.merknad),
          h("h3", {}, "Kolonner"),
          h("ul", {}, tabell.kolonner.map((c) =>
            h("li", {}, h("code", {}, c.navn), ` (${c.datatype}${c.kan_vaere_null ? ", kan være tom" : ""})`),
          )),
          h("h3", {}, "Syntetisk forhåndsvisning (5 fiktive rader)"),
          resultatTabell(preview.kolonner, preview.rader, "syntetisk-preview-tabell"),
          h("p", {},
            h("button", {
              type: "button",
              class: "primar",
              onclick: () => {
                sqlInput.value = eksempelSql;
                sqlInput.focus();
                void kjorTest();
              },
            }, "Testkjør SQL på denne tabellen"),
          ),
        ),
      );
    });
  };

  const lastSkjemaer = async (): Promise<void> => {
    await forsok(k, async () => {
      const skjemaer = await k.api.get<SkjemaInfo[]>(`/admin/koblinger/${String(valgtKobling)}/skjema`);
      erstatt(
        gruppeBoks,
        ...skjemaer.map((s) =>
          h("details", { class: "kort", open: s.skjema === "offentlig" || s.skjema === "bilverksted" },
            h("summary", { style: "cursor:pointer;font-weight:600;" },
              `${BRANSJENAVN[s.skjema] ?? s.skjema} (${s.skjema}) — ${String(s.tabeller.length)} tabeller`,
            ),
            s.beskrivelse ? h("p", { class: "dempet" }, s.beskrivelse) : null,
            h("ul", {}, s.tabeller.map((t) =>
              h("li", {},
                h("button", {
                  type: "button",
                  onclick: () => void visTabell(s.skjema, t),
                }, `${t.navn} (${String(t.kolonner.length)} kolonner)`),
              ),
            )),
          ),
        ),
      );
    });
  };

  const velger = h(
    "select",
    {
      "aria-label": "Databasekobling",
      onchange: (e: Event) => {
        valgtKobling = Number((e.target as HTMLSelectElement).value);
        void lastSkjemaer();
      },
    },
    koblinger.map((kob) => h("option", { value: String(kob.id) }, `${kob.navn} (${kob.dialekt})`)),
  );

  erstatt(
    el,
    h("h1", {}, "Databaser og SQL-utforsker"),
    h("p", { class: "dempet" }, "Utforsk tilgjengelige bransjedatabaser og tabeller med syntetisk forhåndsvisning, og testkjør SELECT-spørringer direkte før du oppretter en predefinert API-spørring."),
    h("p", {}, h("label", {}, "Kobling: ", velger)),
    gruppeBoks,
    detaljBoks,
    h("section", { class: "kort" },
      h("h2", {}, "Live SQL-testkjøring"),
      h("p", { class: "dempet" }, "Bare én SELECT/WITH-setning tillates (kontrollert med sqlglot). Resultatet avkortes til testgrensen."),
      sqlInput,
      h("p", {},
        h("button", { type: "button", class: "primar", "data-testid": "sql-test-kjor", onclick: () => void kjorTest() }, "Kjør testspørring"),
      ),
      sqlResultat,
    ),
  );

  await lastSkjemaer();
}
