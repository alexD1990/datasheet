// Nettleservarianten (nettleser.html): oppgaveruten med en falsk arbeidsbok i minnet, så tillegget
// kan prøves og testes (Playwright) mot compose uten Excel. Ikke med i addin-web-bildet.
import "./stil.css";
import { celleadresse, tolkAdresse } from "./bolker";
import { FalskExcel } from "./excel/falsk";
import type { Celleverdi } from "./excel/flate";
import { kjorBerik } from "./meny";
import { hentOppsett } from "./oppsett";
import { lagPalogging } from "./palogging/velg";
import { sprettopp } from "./palogging/vindu";
import { Oppgaverute } from "./rute";

const excel = new FalskExcel();
const rute = document.getElementById("app");
const bok = document.getElementById("arbeidsbok");

function tolkCelle(t: string): Celleverdi {
  if (t === "") return null;
  return /^-?\d+([.,]\d+)?$/.test(t) && !/^0\d/.test(t) ? Number(t.replace(",", ".")) : t;
}

function tegn(): void {
  if (!bok) return;
  const ark = excel.finnArk(excel.aktivt);
  const { rader, kolonner } = ark.storrelse();
  const m = excel.markering;
  const tabeller = [...excel.tabeller.values()].filter((t) => t.omrade.ark === ark.navn);
  const faner = excel.ark
    .map((a) => `<button type="button" role="tab" class="arkfane" aria-selected="${String(a.navn === excel.aktivt)}" data-ark="${encodeURIComponent(a.navn)}">${a.navn.replace(/[<&]/g, "")}</button>`)
    .join("");
  const ant = { r: Math.max(12, rader + 2), k: Math.max(6, kolonner + 1) };
  let html = `<div role="tablist" aria-label="Ark" class="arkfaner">${faner}</div><div class="rutenett"><table aria-label="Arket ${ark.navn.replace(/[<&]/g, "")}"><thead><tr><th></th>`;
  for (let k = 0; k < ant.k; k++) html += `<th scope="col">${celleadresse(0, k).replace(/\d+$/, "")}</th>`;
  html += "</tr></thead><tbody>";
  for (let r = 0; r < ant.r; r++) {
    html += `<tr><th scope="row">${r + 1}</th>`;
    for (let k = 0; k < ant.k; k++) {
      const c = ark.hent(r, k);
      const valgt = m.ark === ark.navn && r >= m.rad && r < m.rad + m.rader && k >= m.kolonne && k < m.kolonne + m.kolonner;
      const tabell = tabeller.find((t) => r >= t.omrade.rad && r < t.omrade.rad + t.omrade.rader && k >= t.omrade.kolonne && k < t.omrade.kolonne + t.omrade.kolonner);
      const klasser = [valgt ? "valgt" : "", c?.merket ? "merket" : "", tabell ? (r === tabell.omrade.rad ? "tabellhode" : "tabell") : ""].filter(Boolean).join(" ");
      const verdi = ark.vist(r, k);
      const merknad = c?.merknad ? ` title="${c.merknad.replace(/[<&"]/g, (t) => (t === "<" ? "&lt;" : t === "&" ? "&amp;" : "&quot;"))}" data-merknad="1"` : "";
      html += `<td data-celle="${celleadresse(r, k)}" class="${klasser}"${merknad}>${verdi.replace(/[<&]/g, (t) => (t === "<" ? "&lt;" : "&amp;"))}</td>`;
    }
    html += "</tr>";
  }
  html += "</tbody></table></div>";
  const omraade = bok.querySelector(".bokinnhold");
  if (omraade) omraade.innerHTML = html;
  const adr = document.getElementById("markert") as HTMLInputElement | null;
  if (adr && document.activeElement !== adr) adr.value = `${celleadresse(m.rad, m.kolonne)}${m.rader > 1 || m.kolonner > 1 ? `:${celleadresse(m.rad + m.rader - 1, m.kolonne + m.kolonner - 1)}` : ""}`;
}

let anker: { rad: number; kolonne: number } | null = null;

const DEMO_EKSEMPLER: Record<string, { tittel: string; rader: Celleverdi[][] }> = {
  bilverksted: {
    tittel: "Bilverksted (regnr)",
    rader: [["Regnr"], ["EL90123"], ["AB12345"], ["EV44210"], ["DN77801"], ["SU30912"]],
  },
  nettbutikk_kunde: {
    tittel: "Nettbutikk (kundenr)",
    rader: [["Kundenr"], ["K-100001"], ["K-100002"], ["K-100003"], ["K-100004"], ["K-100006"]],
  },
  nettbutikk_vare: {
    tittel: "Nettbutikk (varenr)",
    rader: [["Varenr"], ["SKU-1001"], ["SKU-1002"], ["SKU-1003"], ["SKU-1004"], ["SKU-1006"]],
  },
};

function oppsettBok(kjorHoyreklikk: () => void, demoModus: boolean): void {
  if (!bok) return;
  const demoKnapper = demoModus
    ? `<div class="bokverktoy" style="margin-bottom:0.5rem;display:flex;gap:0.5rem;flex-wrap:wrap;align-items:center;">
        <a href="/demo/" style="margin-right:auto;font-weight:600;">← Tilbake til demo-forsiden</a>
        <span>Eksempelark:</span>
        ${Object.entries(DEMO_EKSEMPLER)
          .map(([id, e]) => `<button type="button" data-eksempel="${id}">${e.tittel}</button>`)
          .join("")}
      </div>`
    : "";
  bok.innerHTML = `
    ${demoKnapper}
    <div class="bokverktoy">
      <label for="markert">Markering</label>
      <input id="markert" size="10" aria-describedby="markert-hint">
      <button type="button" id="marker">Marker</button>
      <button type="button" id="berik-knapp">Berik markering</button>
      <small id="markert-hint">F.eks. A1:A6. Klikk/shift-klikk for å markere, dobbeltklikk for å redigere, høyreklikk for «Berik kolonne».</small>
    </div>
    <details class="fyll">
      <summary>Lim inn verdier</summary>
      <label for="fyll-tekst">Én rad per linje, kolonner skilt med tabulator. Skrives fra første markerte celle.</label>
      <textarea id="fyll-tekst" rows="6"></textarea>
      <button type="button" id="fyll">Skriv i arket</button>
    </details>
    <div class="bokinnhold"></div>
    <div id="hoyreklikk-meny" role="menu" hidden style="position:fixed;z-index:50;background:#fff;border:1px solid #cbd5e1;border-radius:6px;box-shadow:0 8px 24px rgba(15,23,42,0.16);padding:4px;min-width:170px;">
      <button type="button" role="menuitem" id="meny-berik" style="display:block;width:100%;text-align:left;padding:6px 10px;border:0;background:transparent;cursor:pointer;font-weight:600;">Berik kolonne</button>
      <button type="button" role="menuitem" id="meny-tom" style="display:block;width:100%;text-align:left;padding:6px 10px;border:0;background:transparent;cursor:pointer;">Tøm markert celle</button>
    </div>`;
  const meny = document.getElementById("hoyreklikk-meny");
  const skjulMeny = (): void => {
    if (meny) meny.hidden = true;
  };
  document.addEventListener("click", skjulMeny);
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
      excel.marker({ ark: excel.aktivt, rad, kolonne, rader: 1, kolonner: 1 });
    }
    meny.style.left = `${String((e as MouseEvent).clientX)}px`;
    meny.style.top = `${String((e as MouseEvent).clientY)}px`;
    meny.hidden = false;
  });
  document.getElementById("meny-berik")?.addEventListener("click", () => {
    skjulMeny();
    kjorHoyreklikk();
  });
  document.getElementById("berik-knapp")?.addEventListener("click", () => {
    kjorHoyreklikk();
  });
  document.getElementById("meny-tom")?.addEventListener("click", () => {
    skjulMeny();
    excel.fyll(excel.aktivt, excel.markering.rad, excel.markering.kolonne, [[null]]);
  });
  bok.addEventListener("dblclick", (e) => {
    const celle = (e.target as HTMLElement).closest<HTMLElement>("[data-celle]");
    if (!celle?.dataset.celle) return;
    const { rad, kolonne } = tolkAdresse(celle.dataset.celle);
    const na = excel.finnArk(excel.aktivt).vist(rad, kolonne);
    const ny = window.prompt(`Rediger celle ${celle.dataset.celle}:`, na);
    if (ny !== null) {
      excel.fyll(excel.aktivt, rad, kolonne, [[tolkCelle(ny)]]);
    }
  });
  bok.addEventListener("click", (e) => {
    const mal = e.target as HTMLElement;
    const eks = mal.closest<HTMLElement>("[data-eksempel]");
    if (eks?.dataset.eksempel) {
      const valgt = DEMO_EKSEMPLER[eks.dataset.eksempel];
      if (valgt) {
        excel.fyll(excel.aktivt, 0, 0, valgt.rader);
        excel.marker({ ark: excel.aktivt, rad: 0, kolonne: 0, rader: valgt.rader.length, kolonner: 1 });
      }
      return;
    }
    const fane = mal.closest<HTMLElement>("[data-ark]");
    if (fane?.dataset.ark) {
      void excel.aktiverArk(decodeURIComponent(fane.dataset.ark));
      return;
    }
    const celle = mal.closest<HTMLElement>("[data-celle]");
    if (celle?.dataset.celle) {
      const { rad, kolonne } = tolkAdresse(celle.dataset.celle);
      if ((e as MouseEvent).shiftKey && anker) {
        excel.marker({ ark: excel.aktivt, rad: Math.min(anker.rad, rad), kolonne: Math.min(anker.kolonne, kolonne), rader: Math.abs(rad - anker.rad) + 1, kolonner: Math.abs(kolonne - anker.kolonne) + 1 });
      } else {
        anker = { rad, kolonne };
        excel.marker({ ark: excel.aktivt, rad, kolonne, rader: 1, kolonner: 1 });
      }
    }
  });
  document.getElementById("marker")?.addEventListener("click", () => {
    const adr = (document.getElementById("markert") as HTMLInputElement).value;
    try {
      excel.marker({ ark: excel.aktivt, ...tolkAdresse(adr) });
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
  let oppgaverute: Oppgaverute | null = null;
  const kjorHoyreklikk = (): void => {
    const aktiv = oppgaverute;
    if (!aktiv) return;
    void kjorBerik(() => Promise.resolve(aktiv), () => Promise.resolve());
  };
  try {
    const oppsett = await hentOppsett();
    const demoModus = oppsett.palogging === "demo";
    oppsettBok(kjorHoyreklikk, demoModus);
    const bil = DEMO_EKSEMPLER.bilverksted;
    if (demoModus && bil) {
      excel.fyll(excel.aktivt, 0, 0, bil.rader);
      excel.marker({ ark: excel.aktivt, rad: 0, kolonne: 0, rader: bil.rader.length, kolonner: 1 });
    }
    const tilbake = new URL("palogging.html", window.location.href).toString();
    const nyRute = new Oppgaverute(rute, { excel, palogging: lagPalogging(oppsett, sprettopp, tilbake), oppsett, lager: window.sessionStorage });
    oppgaverute = nyRute;
    await nyRute.start();
    // Samme kode som høyreklikkmenyen i Excel kjører (src/meny.ts); i nettleseren er ruten alltid åpen.
    (window as unknown as { datasheetMeny: () => Promise<void> }).datasheetMeny = () => kjorBerik(() => Promise.resolve(nyRute), () => Promise.resolve());
  } catch (e) {
    oppsettBok(kjorHoyreklikk, false);
    rute.textContent = `Tillegget kunne ikke starte: ${e instanceof Error ? e.message : String(e)}`;
  }
}

// Til feilsøking og Playwright: den falske arbeidsboken.
(window as unknown as { datasheetExcel: FalskExcel }).datasheetExcel = excel;
void start();
