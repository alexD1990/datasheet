// Snowflake-inspirert databaseutforsker og SQL-worksheet for analytiker og admin (D5):
// - Venstre objekt-tre (mørk sidebar): skjemaer -> tabeller/views -> kolonner med datatyper + søkefilter
// - Høyre arbeidsflate: SQL-worksheet (Ctrl+Enter / Kjør SQL) øverst, og faner nederst for
//   «Resultat» og «Tabell & Syntetisk forhåndsvisning» (generert kun fra metadata).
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
  bank_kreditt: "Bank og kreditt",
  bilverksted: "Bilverksted",
  nettbutikk: "Nettbutikk",
  offentlig: "Person og offentlig",
  datasheet: "Datasheet (standard)",
};

function kortType(dt: string): string {
  const t = dt.toLowerCase();
  if (t.includes("character") || t === "text") return "TEXT";
  if (t.includes("int")) return "INT";
  if (t.includes("numeric") || t.includes("double") || t.includes("real")) return "NUM";
  if (t.includes("timestamp")) return "TS";
  if (t === "date") return "DATE";
  if (t.includes("bool")) return "BOOL";
  return dt.toUpperCase().slice(0, 6);
}

function celleTekst(v: unknown): string {
  if (v === null || v === undefined) return "";
  if (typeof v === "string" || typeof v === "number" || typeof v === "boolean") return String(v);
  return JSON.stringify(v);
}

function resultatTabell(kolonner: string[], rader: unknown[][], testid: string): HTMLElement {
  return h("div", { class: "rull sf-tabell-rull" },
    h("table", { class: "tabell kompakt sf-tabell", "data-testid": testid },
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
  let alleSkjemaer: SkjemaInfo[] = [];
  let valgtSti = "";
  let aktivFane: "preview" | "resultat" = "preview";
  let sisteResultat: SqlTestSvar | null = null;
  let sistePreview: { skjema: string; tabell: TabellInfo; preview: SyntetiskPreview } | null = null;

  const treBoks = h("div", { class: "sf-tre", "data-testid": "database-grupper" });
  const aktivMerke = h("span", { class: "sf-ws-sti" }, "Ingen tabell valgt");
  const faneBar = h("div", { class: "sf-faner", role: "tablist" });
  const faneInnhold = h("div", { class: "sf-fane-innhold", "data-testid": "database-detalj" });

  const sqlInput = h("textarea", {
    class: "sf-sql-input",
    rows: "6",
    spellcheck: "false",
    placeholder: "SELECT * FROM bank_kreditt.konto_detalj LIMIT 10",
    "data-testid": "sql-test-input",
  });
  sqlInput.value = "SELECT kontonummer, eier_navn, eier_fnr, disponent_navn, bank, kontotype\nFROM bank_kreditt.konto_detalj\nLIMIT 10";

  const sokInput = h("input", {
    type: "search",
    class: "sf-sok",
    placeholder: "Filtrer tabell eller kolonne…",
    "aria-label": "Filtrer tabeller",
  });

  const tegnInspektor = (): void => {
    const knappPreview = h("button", {
      type: "button",
      role: "tab",
      class: aktivFane === "preview" ? "sf-fane aktiv" : "sf-fane",
      "aria-selected": String(aktivFane === "preview"),
      onclick: () => {
        aktivFane = "preview";
        tegnInspektor();
      },
    }, sistePreview ? `Tabell: ${sistePreview.skjema}.${sistePreview.tabell.navn}` : "Tabell & Syntetisk forhåndsvisning");

    const knappResultat = h("button", {
      type: "button",
      role: "tab",
      class: aktivFane === "resultat" ? "sf-fane aktiv" : "sf-fane",
      "aria-selected": String(aktivFane === "resultat"),
      onclick: () => {
        aktivFane = "resultat";
        tegnInspektor();
      },
    }, sisteResultat ? `SQL-resultat (${String(sisteResultat.antall_rader)} rader)` : "SQL-resultat");

    erstatt(faneBar, knappPreview, knappResultat);

    if (aktivFane === "resultat") {
      if (!sisteResultat) {
        erstatt(
          faneInnhold,
          h("div", { class: "sf-tom" },
            h("p", {}, "Kjør en SQL-spørring i feltet over (eller trykk Ctrl+Enter) for å se resultatet her."),
          ),
        );
        return;
      }
      erstatt(
        faneInnhold,
        h("div", { class: "sf-meta-rad", "data-testid": "sql-test-resultat" },
          h("span", { class: "sf-badge-ok" }, `${String(sisteResultat.antall_rader)} rader`),
          sisteResultat.avkortet ? h("span", { class: "sf-badge-warn" }, "Avkortet til testgrense") : null,
        ),
        resultatTabell(sisteResultat.kolonner, sisteResultat.rader, "sql-test-tabell"),
      );
      return;
    }

    if (!sistePreview) {
      erstatt(
        faneInnhold,
        h("div", { class: "sf-tom" },
          h("p", {}, "Velg en tabell eller et view i objekt-treet til venstre for å se kolonner og syntetisk forhåndsvisning."),
        ),
      );
      return;
    }

    const { skjema, tabell, preview } = sistePreview;
    const eksempelSql = `SELECT ${tabell.kolonner.slice(0, 8).map((c) => c.navn).join(", ")}\nFROM ${skjema}.${tabell.navn}\nLIMIT 10`;
    erstatt(
      faneInnhold,
      h("div", { class: "sf-meta-rad" },
        h("span", { class: "sf-badge-info" }, tabell.type === "VIEW" ? "VIEW" : "TABELL"),
        h("span", { class: "sf-badge-synth" }, "Syntetisk forhåndsvisning · ingen ekte rader lest"),
        h("span", { class: "fyll" }),
        h("button", {
          type: "button",
          class: "primar sf-liten-knapp",
          onclick: () => {
            sqlInput.value = eksempelSql;
            void kjorTest();
          },
        }, "▶ Kjør SELECT på denne tabellen"),
      ),
      resultatTabell(preview.kolonner, preview.rader, "syntetisk-preview-tabell"),
      h("details", { class: "sf-kol-detaljer" },
        h("summary", {}, `Skjemadefinisjon (${String(tabell.kolonner.length)} kolonner)`),
        h("table", { class: "tabell kompakt sf-tabell" },
          h("thead", {}, h("tr", {}, ["Kolonne", "Datatype", "Kan være tom"].map((t) => h("th", {}, t)))),
          h("tbody", {}, tabell.kolonner.map((c) =>
            h("tr", {},
              h("td", {}, h("code", {}, c.navn)),
              h("td", {}, h("span", { class: "sf-type-tag" }, c.datatype)),
              h("td", {}, c.kan_vaere_null ? "Ja" : "Nei"),
            ),
          )),
        ),
      ),
    );
  };

  const kjorTest = async (): Promise<void> => {
    const sql = sqlInput.value.trim();
    if (!sql) return;
    await forsok(k, async () => {
      sisteResultat = await k.api.post<SqlTestSvar>("/admin/sql-test", {
        kobling_id: valgtKobling,
        sql,
        parametre: {},
      });
      aktivFane = "resultat";
      tegnInspektor();
    });
  };

  sqlInput.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
      e.preventDefault();
      void kjorTest();
    }
  });

  const velgTabell = async (skjema: string, tabell: TabellInfo): Promise<void> => {
    valgtSti = `${skjema}.${tabell.navn}`;
    aktivMerke.textContent = valgtSti;
    tegnTre();
    await forsok(k, async () => {
      const preview = await k.api.get<SyntetiskPreview>(
        `/admin/koblinger/${String(valgtKobling)}/forhandsvisning?skjema=${encodeURIComponent(skjema)}&tabell=${encodeURIComponent(tabell.navn)}`,
      );
      sistePreview = { skjema, tabell, preview };
      aktivFane = "preview";
      tegnInspektor();
    });
  };

  const tegnTre = (): void => {
    const q = sokInput.value.trim().toLowerCase();
    const elementer = alleSkjemaer
      .map((s) => {
        const treffTabeller = q
          ? s.tabeller.filter(
              (t) =>
                s.skjema.toLowerCase().includes(q) ||
                t.navn.toLowerCase().includes(q) ||
                t.kolonner.some((c) => c.navn.toLowerCase().includes(q)),
            )
          : s.tabeller;
        if (!treffTabeller.length) return null;
        return h(
          "details",
          {
            class: "sf-skjema",
            open: Boolean(q) || s.skjema === "bank_kreditt" || s.skjema === "offentlig" || s.skjema === "bilverksted",
          },
          h("summary", { class: "sf-skjema-rad" },
            h("span", { class: "sf-skjema-navn" }, BRANSJENAVN[s.skjema] ?? s.skjema),
            h("span", { class: "sf-skjema-kode" }, `${s.skjema} · ${String(treffTabeller.length)}`),
          ),
          h("ul", { class: "sf-tabell-liste" }, treffTabeller.map((t) => {
            const sti = `${s.skjema}.${t.navn}`;
            const erValgt = sti === valgtSti;
            return h("li", {},
              h("button", {
                type: "button",
                class: erValgt ? "sf-tabell-knapp aktiv" : "sf-tabell-knapp",
                onclick: () => void velgTabell(s.skjema, t),
              },
                h("span", { class: "sf-obj-ikon" }, t.type === "VIEW" ? "V" : "T"),
                h("span", { class: "sf-obj-navn" }, t.navn),
                h("span", { class: "sf-obj-ant" }, String(t.kolonner.length)),
              ),
              erValgt
                ? h("ul", { class: "sf-kol-liste" }, t.kolonner.map((c) =>
                    h("li", { class: "sf-kol-element" },
                      h("span", {}, c.navn),
                      h("span", { class: "sf-kol-type" }, kortType(c.datatype)),
                    ),
                  ))
                : null,
            );
          })),
        );
      })
      .filter((x): x is HTMLDetailsElement => x !== null);

    erstatt(treBoks, ...(elementer.length ? elementer : [h("p", { class: "sf-tre-tom" }, "Ingen treff.")]));
  };

  sokInput.addEventListener("input", tegnTre);

  const lastSkjemaer = async (): Promise<void> => {
    await forsok(k, async () => {
      alleSkjemaer = await k.api.get<SkjemaInfo[]>(`/admin/koblinger/${String(valgtKobling)}/skjema`);
      tegnTre();
      // Forhåndsvelg første interessante tabell (bank_kreditt.konto_detalj hvis den finnes).
      const bank = alleSkjemaer.find((s) => s.skjema === "bank_kreditt");
      const konto = bank?.tabeller.find((t) => t.navn === "konto_detalj") ?? alleSkjemaer[0]?.tabeller[0];
      const skj = bank && konto ? bank.skjema : alleSkjemaer[0]?.skjema;
      if (skj && konto) {
        await velgTabell(skj, konto);
      } else {
        tegnInspektor();
      }
    });
  };

  const velger = h(
    "select",
    {
      class: "sf-kobling-velger",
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
    h("div", { class: "sf-workbench" },
      h("aside", { class: "sf-sidebar", "aria-label": "Objektutforsker" },
        h("div", { class: "sf-sidebar-topp" },
          h("span", { class: "sf-sidebar-tittel" }, "OBJEKTUTFORSKER"),
          velger,
          sokInput,
        ),
        treBoks,
      ),
      h("section", { class: "sf-main" },
        h("div", { class: "sf-worksheet" },
          h("div", { class: "sf-ws-bar" },
            h("span", { class: "sf-ws-tittel" }, "SQL-worksheet"),
            aktivMerke,
            h("span", { class: "fyll" }),
            h("a", { class: "sf-ws-lenke", href: "#/ny" }, "+ Lag ny API-spørring"),
            h("button", {
              type: "button",
              class: "primar sf-kjor-knapp",
              "data-testid": "sql-test-kjor",
              onclick: () => void kjorTest(),
            }, "▶ Kjør SQL"),
          ),
          sqlInput,
          h("div", { class: "sf-ws-fot" }, "Kun én SELECT/WITH-setning tillates (sqlglot). Trykk Ctrl+Enter for å kjøre."),
        ),
        h("div", { class: "sf-inspector" },
          faneBar,
          faneInnhold,
        ),
      ),
    ),
  );

  await lastSkjemaer();
}
