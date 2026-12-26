// Verifisering av hash-kjedene og styringsloggen (hvem som har sett i loggen).
import type { Kjede, Styringsrad, Verifisering } from "../api";
import { HANDLINGSNAVN, antall, brukernavn, erstatt, h, tid } from "../dom";
import { forsok, type Kontekst } from "../kontekst";
import { parametertekst } from "./logg";

const PERIODESTATUS: Record<string, string> = {
  apen: "Åpen",
  avsluttet: "Avsluttet",
  slettet: "Slettet (kontrollpunkt beholdt)",
};

function kjede(tittel: string, k: Kjede, testid: string): HTMLElement {
  const perioder = k.perioder ?? [];
  return h("section", { class: `adm-panel ${k.ok ? "adm-panel-live ok" : "adm-panel-feil brudd"}`, "data-testid": testid },
    h("div", { class: "adm-panel-hode" },
      h("div", { class: "sp-basket-tittelrad" },
        h("span", { class: `sp-dot ${k.ok ? "sp-dot-live" : "adm-dot-feil"}`, "aria-hidden": "true" }),
        h("h2", { class: "adm-panel-tittel" }, tittel),
      ),
      h("span", { class: k.ok ? "sp-merke sp-merke-live" : "sp-merke adm-merke-feil" }, k.ok ? "Hel kjede" : `${String(k.feil_totalt)} feil`),
    ),
    h("div", { class: "adm-panel-skjema" },
      h("p", { class: "stor" }, k.ok ? "Kjeden er hel" : `Kjeden er brutt: ${String(k.feil_totalt)} feil`),
      h("p", {}, `${antall(k.antall, "rad", "rader")}. Siste hash: `, h("code", {}, k.siste_hash)),
      h("p", { class: "dempet" }, "Kontrollpunkter (antall rader og siste hash per periode) skrives som JSON til API-ets standardutgang for kundens logginnsamling i sikker sone (B15, B23). Sammenlign verdiene mot siste lagrede kontrollpunkt utenfor databasen."),
      perioder.length
        ? h("div", { class: "rull" },
            h("table", { class: "tabell kompakt", "data-testid": `${testid}-perioder` },
              h("thead", {}, h("tr", {}, ["Periode", "Nøkkel-ID", "Status", "Rader", "Siste hash"].map((t) => h("th", {}, t)))),
              h("tbody", {}, perioder.map((p) =>
                h("tr", { class: p.ok ? "" : "brudd" },
                  h("td", {}, p.periode),
                  h("td", {}, h("code", {}, p.nokkel_id)),
                  h("td", {}, PERIODESTATUS[p.status] ?? p.status),
                  h("td", { class: "tall" }, String(p.antall_rader)),
                  h("td", {}, h("code", {}, p.siste_hash.slice(0, 12))),
                ),
              )),
            ),
          )
        : null,
      k.feil.length ? h("ul", {}, k.feil.map((f) => h("li", {}, f.id !== null ? `Rad ${String(f.id)}: ${f.feil}` : f.feil))) : null,
    ),
  );
}

export function verifiseringsside(k: Kontekst, el: HTMLElement): void {
  const ut = h("div");
  erstatt(
    el,
    h(
      "div",
      { class: "adm-side" },
      h(
        "div",
        { class: "adm-hode" },
        h(
          "div",
          {},
          h("h1", {}, "Verifisering"),
          h("p", { class: "adm-ingress" }, "Kontrollerer kryptografisk at ingen rader i revisjonsloggen eller styringsloggen er endret, slettet eller satt inn i ettertid."),
        ),
        h("button", {
          class: "primar",
          type: "button",
          onclick: () => void forsok(k, async () => {
            const v = await k.api.get<Verifisering>("/styring/logg/verifiser");
            erstatt(ut, h("div", { class: "to" }, kjede("Revisjonsloggen", v, "kjede-kjoring"), kjede("Styringsloggen", v.styringslogg, "kjede-styring")));
          }),
        }, "Verifiser kjedene"),
      ),
      ut,
    ),
  );
}

export async function styringsloggside(k: Kontekst, el: HTMLElement): Promise<void> {
  const rader = await k.api.get<Styringsrad[]>("/styring/styringslogg?grense=200");
  erstatt(
    el,
    h(
      "div",
      { class: "adm-side" },
      h(
        "div",
        { class: "adm-hode" },
        h(
          "div",
          {},
          h("h1", {}, "Styringslogg"),
          h("p", { class: "adm-ingress" }, "Hvem som har søkt i, eksportert og verifisert revisjonsloggen. Også denne visningen logges."),
        ),
        h("span", { class: "sp-teller sp-teller-annet adm-hode-badge" }, `${String(rader.length)} hendelser`),
      ),
      h(
        "section",
        { class: "adm-panel adm-panel-mork" },
        h(
          "div",
          { class: "adm-panel-hode" },
          h("div", { class: "sp-basket-tittelrad" },
            h("span", { class: "sp-dot sp-dot-utkast", "aria-hidden": "true" }),
            h("h2", { class: "adm-panel-tittel" }, "Siste 200 styringshendelser"),
          ),
          h("span", { class: "adm-panel-sub" }, "Revisjonsspor for kontroll- og sikkerhetshandlinger"),
        ),
        h(
          "div",
          { class: "rull" },
          h("table", { class: "tabell kompakt adm-panel-tabell", "data-testid": "styringslogg" },
            h("thead", {}, h("tr", {}, ["Tid", "Bruker", "Handling", "Detaljer", "Rader"].map((t) => h("th", {}, t)))),
            h("tbody", {}, rader.map((r) =>
              h("tr", { "data-handling": r.handling },
                h("td", {}, tid(r.tid)),
                h("td", {}, brukernavn(r.bruker, r.bruker_id)),
                h("td", {}, h("span", { class: "sp-merke sp-merke-utkast" }, HANDLINGSNAVN[r.handling] ?? r.handling)),
                h("td", { class: "parametre" }, parametertekst(r.detaljer)),
                h("td", { class: "tall" }, r.antall_rader ?? ""),
              ),
            )),
          ),
        ),
      ),
    ),
  );
}
