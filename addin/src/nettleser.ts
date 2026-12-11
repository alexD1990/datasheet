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

function oppsettBok(): void {
  if (!bok) return;
  bok.innerHTML = `
    <div class="bokverktoy">
      <label for="markert">Markering</label>
      <input id="markert" size="10" aria-describedby="markert-hint">
      <button type="button" id="marker">Marker</button>
      <small id="markert-hint">F.eks. A1:A6. Du kan også klikke og shift-klikke i arket.</small>
    </div>
    <details class="fyll">
      <summary>Lim inn verdier</summary>
      <label for="fyll-tekst">Én rad per linje, kolonner skilt med tabulator. Skrives fra første markerte celle.</label>
      <textarea id="fyll-tekst" rows="6"></textarea>
      <button type="button" id="fyll">Skriv i arket</button>
    </details>
    <div class="bokinnhold"></div>`;
  bok.addEventListener("click", (e) => {
    const mal = e.target as HTMLElement;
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
  oppsettBok();
  try {
    const oppsett = await hentOppsett();
    const tilbake = new URL("palogging.html", window.location.href).toString();
    const oppgaverute = new Oppgaverute(rute, { excel, palogging: lagPalogging(oppsett, sprettopp, tilbake), oppsett, lager: window.sessionStorage });
    await oppgaverute.start();
    // Samme kode som høyreklikkmenyen i Excel kjører (src/meny.ts); i nettleseren er ruten alltid åpen.
    (window as unknown as { datasheetMeny: () => Promise<void> }).datasheetMeny = () => kjorBerik(() => Promise.resolve(oppgaverute), () => Promise.resolve());
  } catch (e) {
    rute.textContent = `Tillegget kunne ikke starte: ${e instanceof Error ? e.message : String(e)}`;
  }
}

// Til feilsøking og Playwright: den falske arbeidsboken.
(window as unknown as { datasheetExcel: FalskExcel }).datasheetExcel = excel;
void start();
