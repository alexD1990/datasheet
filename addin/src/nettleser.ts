// Nettleservarianten (nettleser.html):
// - I demo-modus: forenklet venstremeny (DemoBerikPanel) og stort, interaktivt regneark med
//   dra-markering, direkte skriving i celler, Delete, piltaster, Ctrl+V og høyreklikk → Berik.
// - I Keycloak/CI-modus: opprinnelig Oppgaverute og testverktøylinje for Playwright.
import "./stil.css";
import { celleadresse, tolkAdresse } from "./bolker";
import { DemoBerikPanel } from "./demo-panel";
import { FalskExcel } from "./excel/falsk";
import type { Celleverdi } from "./excel/flate";
import { kjorBerik } from "./meny";
import type { Nokkeltype } from "./nokkeltyper";
import { hentOppsett } from "./oppsett";
import { lagPalogging } from "./palogging/velg";
import { sprettopp } from "./palogging/vindu";
import { Oppgaverute } from "./rute";

const excel = new FalskExcel();
const rute = document.getElementById("app");
const bok = document.getElementById("arbeidsbok");

interface EksempelArk {
  tittel: string;
  nokkeltype: Nokkeltype;
  rader: Celleverdi[][];
}

const DEMO_EKSEMPLER: Record<string, EksempelArk> = {
  bilverksted: {
    tittel: "Bilverksted (regnr)",
    nokkeltype: "regnr",
    rader: [["Regnr"], ["EL90123"], ["AB12345"], ["EV44210"], ["DN77801"], ["SU30912"], ["KH55104"]],
  },
  person: {
    tittel: "Person / Offentlig (fnr)",
    nokkeltype: "fnr",
    rader: [
      ["Fødselsnummer"],
      ["01819639112"],
      ["01827822651"],
      ["01848003480"],
      ["01852361863"],
      ["01855116355"],
      ["01859300304"],
    ],
  },
  virksomhet: {
    tittel: "Virksomhet (orgnr)",
    nokkeltype: "orgnr",
    rader: [
      ["Orgnr"],
      ["800971462"],
      ["801624278"],
      ["801920993"],
      ["801985033"],
      ["801990924"],
      ["802282923"],
    ],
  },
  konto: {
    tittel: "Bank / Konto (kontonr)",
    nokkeltype: "kontonr",
    rader: [
      ["Kontonummer"],
      ["96010122195"],
      ["96010170564"],
      ["96010209177"],
      ["96010229194"],
      ["96010427115"],
      ["96010435525"],
    ],
  },
  nettbutikk_kunde: {
    tittel: "Nettbutikk – Kunder (kundenr)",
    nokkeltype: "kundenr",
    rader: [["Kundenr"], ["K-100001"], ["K-100002"], ["K-100003"], ["K-100004"], ["K-100005"], ["K-100006"]],
  },
  nettbutikk_vare: {
    tittel: "Nettbutikk – Varer (varenr)",
    nokkeltype: "varenr",
    rader: [["Varenr"], ["SKU-1001"], ["SKU-1002"], ["SKU-1003"], ["SKU-1004"], ["SKU-1005"], ["SKU-1006"]],
  },
};

function tolkCelle(t: string): Celleverdi {
  if (t === "") return null;
  return /^-?\d+([.,]\d+)?$/.test(t) && !/^0\d/.test(t) ? Number(t.replace(",", ".")) : t;
}

let anker: { rad: number; kolonne: number } = { rad: 0, kolonne: 0 };
let drar = false;
let redigerer: { rad: number; kolonne: number } | null = null;
let erDemoModus = false;
let antallRader = 28;
let antallKolonner = 10;

function tegn(): void {
  if (!bok) return;
  const ark = excel.finnArk(excel.aktivt);
  const { rader, kolonner } = ark.storrelse();
  const m = excel.markering;
  const tabeller = [...excel.tabeller.values()].filter((t) => t.omrade.ark === ark.navn);
  const faner = excel.ark
    .map(
      (a) =>
        `<button type="button" role="tab" class="arkfane" aria-selected="${String(a.navn === excel.aktivt)}" data-ark="${encodeURIComponent(a.navn)}">${a.navn.replace(/[<&]/g, "")}</button>`,
    )
    .join("");
  const minR = erDemoModus ? 28 : 12;
  const minK = erDemoModus ? 10 : 6;
  antallRader = Math.max(minR, rader + 4);
  antallKolonner = Math.max(minK, kolonner + 2);

  let html = `<div role="tablist" aria-label="Ark" class="arkfaner">${faner}</div><div class="rutenett" tabindex="0"><table aria-label="Arket ${ark.navn.replace(/[<&]/g, "")}"><thead><tr><th></th>`;
  for (let k = 0; k < antallKolonner; k++) html += `<th scope="col">${celleadresse(0, k).replace(/\d+$/, "")}</th>`;
  html += "</tr></thead><tbody>";
  for (let r = 0; r < antallRader; r++) {
    html += `<tr><th scope="row">${String(r + 1)}</th>`;
    for (let k = 0; k < antallKolonner; k++) {
      const c = ark.hent(r, k);
      const valgt =
        m.ark === ark.navn &&
        r >= m.rad &&
        r < m.rad + m.rader &&
        k >= m.kolonne &&
        k < m.kolonne + m.kolonner;
      const aktiv = m.ark === ark.navn && r === anker.rad && k === anker.kolonne;
      const tabell = tabeller.find(
        (t) =>
          r >= t.omrade.rad &&
          r < t.omrade.rad + t.omrade.rader &&
          k >= t.omrade.kolonne &&
          k < t.omrade.kolonne + t.omrade.kolonner,
      );
      const klasser = [
        valgt ? "valgt" : "",
        aktiv ? "aktiv-celle" : "",
        c?.merket ? "merket" : "",
        tabell ? (r === tabell.omrade.rad ? "tabellhode" : "tabell") : "",
      ]
        .filter(Boolean)
        .join(" ");
      const verdi = ark.vist(r, k);
      const merknad = c?.merknad
        ? ` title="${c.merknad.replace(/[<&"]/g, (t) => (t === "<" ? "&lt;" : t === "&" ? "&amp;" : "&quot;"))}" data-merknad="1"`
        : "";
      html += `<td data-celle="${celleadresse(r, k)}" data-r="${String(r)}" data-k="${String(k)}" class="${klasser}"${merknad}>${verdi.replace(/[<&]/g, (t) => (t === "<" ? "&lt;" : "&amp;"))}</td>`;
    }
    html += "</tr>";
  }
  html += "</tbody></table></div>";

  const omraade = bok.querySelector(".bokinnhold");
  const rutenettFor = bok.querySelector<HTMLElement>(".rutenett");
  const scrollTop = rutenettFor?.scrollTop ?? 0;
  const scrollLeft = rutenettFor?.scrollLeft ?? 0;
  if (omraade) omraade.innerHTML = html;
  const rutenettEtter = bok.querySelector<HTMLElement>(".rutenett");
  if (rutenettEtter) {
    rutenettEtter.scrollTop = scrollTop;
    rutenettEtter.scrollLeft = scrollLeft;
  }

  const adr = document.getElementById("markert") as HTMLInputElement | null;
  if (adr && document.activeElement !== adr) {
    adr.value = `${celleadresse(m.rad, m.kolonne)}${m.rader > 1 || m.kolonner > 1 ? `:${celleadresse(m.rad + m.rader - 1, m.kolonne + m.kolonner - 1)}` : ""}`;
  }
}

function markerOmrade(fra: { rad: number; kolonne: number }, til: { rad: number; kolonne: number }): void {
  excel.marker({
    ark: excel.aktivt,
    rad: Math.min(fra.rad, til.rad),
    kolonne: Math.min(fra.kolonne, til.kolonne),
    rader: Math.abs(til.rad - fra.rad) + 1,
    kolonner: Math.abs(til.kolonne - fra.kolonne) + 1,
  });
}

function tomMarkering(): void {
  const m = excel.markering;
  const tomme: Celleverdi[][] = Array.from({ length: m.rader }, () =>
    Array.from({ length: m.kolonner }, () => null),
  );
  excel.fyll(m.ark, m.rad, m.kolonne, tomme);
}

function tomHeleArket(): void {
  const ark = excel.finnArk(excel.aktivt);
  const { rader, kolonner } = ark.storrelse();
  if (rader === 0 || kolonner === 0) return;
  const tomme: Celleverdi[][] = Array.from({ length: rader }, () =>
    Array.from({ length: kolonner }, () => null),
  );
  excel.fyll(excel.aktivt, 0, 0, tomme);
}

function startInlineRedigering(rad: number, kolonne: number, forsteTegn?: string): void {
  if (!bok) return;
  const td = bok.querySelector<HTMLTableCellElement>(`td[data-r="${String(rad)}"][data-k="${String(kolonne)}"]`);
  if (!td) return;
  redigerer = { rad, kolonne };
  const na = excel.finnArk(excel.aktivt).vist(rad, kolonne);
  const input = document.createElement("input");
  input.type = "text";
  input.className = "celle-editor";
  input.value = forsteTegn !== undefined ? forsteTegn : na;
  td.textContent = "";
  td.append(input);
  input.focus();
  if (forsteTegn === undefined) input.select();

  let ferdig = false;
  const lagre = (flytt?: "ned" | "hoyre"): void => {
    if (ferdig) return;
    ferdig = true;
    redigerer = null;
    excel.fyll(excel.aktivt, rad, kolonne, [[tolkCelle(input.value)]]);
    if (flytt === "ned") {
      const neste = Math.min(antallRader - 1, rad + 1);
      anker = { rad: neste, kolonne };
      markerOmrade(anker, anker);
    } else if (flytt === "hoyre") {
      const neste = Math.min(antallKolonner - 1, kolonne + 1);
      anker = { rad, kolonne: neste };
      markerOmrade(anker, anker);
    }
    bok.querySelector<HTMLElement>(".rutenett")?.focus();
  };

  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      lagre("ned");
    } else if (e.key === "Tab") {
      e.preventDefault();
      lagre("hoyre");
    } else if (e.key === "Escape") {
      e.preventDefault();
      ferdig = true;
      redigerer = null;
      tegn();
      bok.querySelector<HTMLElement>(".rutenett")?.focus();
    }
  });
  input.addEventListener("blur", () => {
    lagre();
  });
}

function oppsettBok(
  kjorHoyreklikk: () => void,
  demoModus: boolean,
  vedEksempelValgt?: (nokkeltype: Nokkeltype) => void,
): void {
  if (!bok) return;
  erDemoModus = demoModus;

  const toppHtml = demoModus
    ? `<div class="eksempel-bar" role="toolbar" aria-label="Eksempelark">
        <span>Eksempelark:</span>
        ${Object.entries(DEMO_EKSEMPLER)
          .map(
            ([id, e], i) =>
              `<button type="button" data-eksempel="${id}" class="${i === 0 ? "aktiv-eks" : ""}">${e.tittel}</button>`,
          )
          .join("")}
        <button type="button" id="tom-ark" style="margin-left:auto;">Tøm ark</button>
      </div>`
    : `<div class="bokverktoy">
        <label for="markert">Markering</label>
        <input id="markert" size="10" aria-describedby="markert-hint">
        <button type="button" id="marker">Marker</button>
        <small id="markert-hint">F.eks. A1:A6. Du kan også klikke og dra i arket.</small>
      </div>
      <details class="fyll">
        <summary>Lim inn verdier</summary>
        <label for="fyll-tekst">Én rad per linje, kolonner skilt med tabulator. Skrives fra første markerte celle.</label>
        <textarea id="fyll-tekst" rows="6"></textarea>
        <button type="button" id="fyll">Skriv i arket</button>
      </details>`;

  bok.innerHTML = `
    ${toppHtml}
    <div class="bokinnhold"></div>
    <div id="hoyreklikk-meny" role="menu" hidden style="position:fixed;z-index:50;background:#fff;border:1px solid #cbd5e1;border-radius:6px;box-shadow:0 8px 24px rgba(15,23,42,0.16);padding:4px;min-width:170px;">
      <button type="button" role="menuitem" id="meny-berik" style="display:block;width:100%;text-align:left;padding:6px 10px;border:0;background:transparent;cursor:pointer;font-weight:600;">Berik</button>
      <button type="button" role="menuitem" id="meny-tom" style="display:block;width:100%;text-align:left;padding:6px 10px;border:0;background:transparent;cursor:pointer;">Tøm markerte celler</button>
    </div>`;

  const meny = document.getElementById("hoyreklikk-meny");
  const skjulMeny = (): void => {
    if (meny) meny.hidden = true;
  };
  document.addEventListener("click", skjulMeny);
  window.addEventListener("mouseup", () => {
    drar = false;
  });

  // Dra-markering med venstre museknapp nedover og bortover.
  bok.addEventListener("mousedown", (e) => {
    if (e.button !== 0) return;
    if ((e.target as HTMLElement).closest("input.celle-editor")) return;
    const celle = (e.target as HTMLElement).closest<HTMLElement>("[data-celle]");
    if (!celle?.dataset.celle) return;
    skjulMeny();
    const { rad, kolonne } = tolkAdresse(celle.dataset.celle);
    if (e.shiftKey) {
      markerOmrade(anker, { rad, kolonne });
    } else {
      anker = { rad, kolonne };
      markerOmrade(anker, anker);
    }
    drar = true;
    bok.querySelector<HTMLElement>(".rutenett")?.focus();
  });

  bok.addEventListener("mouseover", (e) => {
    if (!drar) return;
    const celle = (e.target as HTMLElement).closest<HTMLElement>("[data-celle]");
    if (!celle?.dataset.celle) return;
    const { rad, kolonne } = tolkAdresse(celle.dataset.celle);
    markerOmrade(anker, { rad, kolonne });
  });

  // Høyreklikk → Berik / Tøm markerte celler.
  bok.addEventListener("contextmenu", (e) => {
    const celle = (e.target as HTMLElement).closest<HTMLElement>("[data-celle]");
    if (!celle?.dataset.celle || !meny) return;
    e.preventDefault();
    const { rad, kolonne } = tolkAdresse(celle.dataset.celle);
    const m = excel.markering;
    const inne =
      m.ark === excel.aktivt &&
      rad >= m.rad &&
      rad < m.rad + m.rader &&
      kolonne >= m.kolonne &&
      kolonne < m.kolonne + m.kolonner;
    if (!inne) {
      anker = { rad, kolonne };
      markerOmrade(anker, anker);
    }
    meny.style.left = `${String(e.clientX)}px`;
    meny.style.top = `${String(e.clientY)}px`;
    meny.hidden = false;
  });

  document.getElementById("meny-berik")?.addEventListener("click", () => {
    skjulMeny();
    kjorHoyreklikk();
  });
  document.getElementById("meny-tom")?.addEventListener("click", () => {
    skjulMeny();
    tomMarkering();
  });

  // Dobbeltklikk for å redigere rett i cellen.
  bok.addEventListener("dblclick", (e) => {
    const celle = (e.target as HTMLElement).closest<HTMLElement>("[data-celle]");
    if (!celle?.dataset.celle) return;
    const { rad, kolonne } = tolkAdresse(celle.dataset.celle);
    startInlineRedigering(rad, kolonne);
  });

  // Tastatur: skriv rett i cellen, Delete/Backspace tømmer markerte celler, piltaster navigerer.
  bok.addEventListener("keydown", (e) => {
    if (redigerer) return;
    const aktivtEl = document.activeElement;
    if (aktivtEl && (aktivtEl.tagName === "INPUT" || aktivtEl.tagName === "TEXTAREA" || aktivtEl.tagName === "SELECT")) {
      return;
    }
    if (e.key === "Delete" || e.key === "Backspace") {
      e.preventDefault();
      tomMarkering();
      return;
    }
    if (e.key === "Enter" || e.key === "F2") {
      e.preventDefault();
      startInlineRedigering(anker.rad, anker.kolonne);
      return;
    }
    const piler: Record<string, [number, number]> = {
      ArrowUp: [-1, 0],
      ArrowDown: [1, 0],
      ArrowLeft: [0, -1],
      ArrowRight: [0, 1],
    };
    const delta = piler[e.key];
    if (delta) {
      e.preventDefault();
      const m = excel.markering;
      const kantR = e.shiftKey ? (anker.rad === m.rad ? m.rad + m.rader - 1 : m.rad) : anker.rad;
      const kantK = e.shiftKey ? (anker.kolonne === m.kolonne ? m.kolonne + m.kolonner - 1 : m.kolonne) : anker.kolonne;
      const nyR = Math.max(0, Math.min(antallRader - 1, kantR + delta[0]));
      const nyK = Math.max(0, Math.min(antallKolonner - 1, kantK + delta[1]));
      if (e.shiftKey) {
        markerOmrade(anker, { rad: nyR, kolonne: nyK });
      } else {
        anker = { rad: nyR, kolonne: nyK };
        markerOmrade(anker, anker);
      }
      return;
    }
    // Vanlig tegn: begynn å skrive rett inn i aktiv celle!
    if (e.key.length === 1 && !e.ctrlKey && !e.metaKey && !e.altKey) {
      e.preventDefault();
      startInlineRedigering(anker.rad, anker.kolonne, e.key);
    }
  });

  // Lim inn (Ctrl+V) rett inn i arket fra utklippstavlen.
  bok.addEventListener("paste", (e) => {
    if (redigerer) return;
    const aktivtEl = document.activeElement;
    if (aktivtEl && (aktivtEl.tagName === "INPUT" || aktivtEl.tagName === "TEXTAREA")) return;
    const tekst = e.clipboardData?.getData("text/plain");
    if (!tekst) return;
    e.preventDefault();
    const rader = tekst
      .replace(/\r/g, "")
      .split("\n")
      .filter((l, i, arr) => !(i === arr.length - 1 && l === ""))
      .map((l) => l.split("\t").map(tolkCelle));
    if (rader.length) {
      excel.fyll(excel.aktivt, excel.markering.rad, excel.markering.kolonne, rader);
    }
  });

  bok.addEventListener("click", (e) => {
    const mal = e.target as HTMLElement;
    const eks = mal.closest<HTMLElement>("[data-eksempel]");
    if (eks?.dataset.eksempel) {
      const valgt = DEMO_EKSEMPLER[eks.dataset.eksempel];
      if (valgt) {
        bok.querySelectorAll("[data-eksempel]").forEach((knapp) => {
          knapp.classList.remove("aktiv-eks");
        });
        eks.classList.add("aktiv-eks");
        tomHeleArket();
        excel.fyll(excel.aktivt, 0, 0, valgt.rader);
        anker = { rad: 0, kolonne: 0 };
        excel.marker({ ark: excel.aktivt, rad: 0, kolonne: 0, rader: valgt.rader.length, kolonner: 1 });
        vedEksempelValgt?.(valgt.nokkeltype);
      }
      return;
    }
    const fane = mal.closest<HTMLElement>("[data-ark]");
    if (fane?.dataset.ark) {
      void excel.aktiverArk(decodeURIComponent(fane.dataset.ark));
    }
  });

  document.getElementById("tom-ark")?.addEventListener("click", () => {
    tomHeleArket();
    anker = { rad: 0, kolonne: 0 };
    markerOmrade(anker, anker);
  });

  document.getElementById("marker")?.addEventListener("click", () => {
    const adr = (document.getElementById("markert") as HTMLInputElement).value;
    try {
      const m = tolkAdresse(adr);
      anker = { rad: m.rad, kolonne: m.kolonne };
      excel.marker({ ark: excel.aktivt, ...m });
    } catch {
      (document.getElementById("markert") as HTMLInputElement).setAttribute("aria-invalid", "true");
    }
  });

  document.getElementById("fyll")?.addEventListener("click", () => {
    const tekst = (document.getElementById("fyll-tekst") as HTMLTextAreaElement).value.replace(/\r/g, "");
    const rader = tekst.split("\n").map((l) => l.split("\t").map(tolkCelle));
    excel.fyll(excel.aktivt, excel.markering.rad, excel.markering.kolonne, rader);
  });

  excel.vedEndring(tegn);
  tegn();
}

async function start(): Promise<void> {
  if (!rute) return;
  try {
    const oppsett = await hentOppsett();
    const demoModus = oppsett.palogging === "demo";
    const tilbake = new URL("palogging.html", window.location.href).toString();
    const palogging = lagPalogging(oppsett, sprettopp, tilbake);

    if (demoModus) {
      document.body.classList.add("demo-saksbehandler");
      const panel = new DemoBerikPanel(rute, { excel, palogging, oppsett });
      oppsettBok(
        () => {
          void panel.kjorBerikelse();
        },
        true,
        (nokkeltype) => {
          panel.settNokkeltype(nokkeltype);
        },
      );
      const bil = DEMO_EKSEMPLER.bilverksted;
      if (bil) {
        excel.fyll(excel.aktivt, 0, 0, bil.rader);
        anker = { rad: 0, kolonne: 0 };
        excel.marker({ ark: excel.aktivt, rad: 0, kolonne: 0, rader: bil.rader.length, kolonner: 1 });
      }
      await panel.start();
      (window as unknown as { datasheetMeny: () => Promise<void> }).datasheetMeny = () => panel.kjorBerikelse();
      return;
    }

    let oppgaverute: Oppgaverute | null = null;
    oppsettBok(() => {
      const aktiv = oppgaverute;
      if (aktiv) void kjorBerik(() => Promise.resolve(aktiv), () => Promise.resolve());
    }, false);
    const nyRute = new Oppgaverute(rute, { excel, palogging, oppsett, lager: window.sessionStorage });
    oppgaverute = nyRute;
    await nyRute.start();
    (window as unknown as { datasheetMeny: () => Promise<void> }).datasheetMeny = () =>
      kjorBerik(() => Promise.resolve(nyRute), () => Promise.resolve());
  } catch (e) {
    oppsettBok(() => undefined, false);
    rute.textContent = `Tillegget kunne ikke starte: ${e instanceof Error ? e.message : String(e)}`;
  }
}

void start();
