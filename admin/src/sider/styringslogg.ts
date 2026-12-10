// Verifisering av hash-kjedene og styringsloggen (hvem som har sett i loggen).
import type { Kjede, Styringsrad, Verifisering } from "../api";
import { HANDLINGSNAVN, erstatt, h, navnOgId, tid } from "../dom";
import { forsok, type Kontekst } from "../kontekst";

function kjede(tittel: string, k: Kjede, testid: string): HTMLElement {
  return h("section", { class: `kort ${k.ok ? "ok" : "brudd"}`, "data-testid": testid },
    h("h2", {}, tittel),
    h("p", { class: "stor" }, k.ok ? "Kjeden er hel" : `Kjeden er brutt: ${String(k.feil_totalt)} feil`),
    h("p", {}, `${String(k.antall)} rader. Siste hash: `, h("code", {}, k.siste_hash)),
    h("p", { class: "dempet" }, "Sammenlign antall og siste hash med kontrollpunktet utenfor metadatabasen."),
    k.feil.length ? h("ul", {}, k.feil.map((f) => h("li", {}, `Rad ${String(f.id)}: ${f.feil}`))) : null,
  );
}

export function verifiseringsside(k: Kontekst, el: HTMLElement): void {
  const ut = h("div");
  erstatt(el,
    h("h1", {}, "Verifisering"),
    h("p", { class: "dempet" }, "Sjekker at ingen rader i revisjonsloggen eller styringsloggen er endret, slettet eller satt inn i ettertid. Verifiseringen logges."),
    h("button", {
      class: "primar",
      type: "button",
      onclick: () => void forsok(k, async () => {
        const v = await k.api.get<Verifisering>("/styring/logg/verifiser");
        erstatt(ut, h("div", { class: "to" }, kjede("Revisjonsloggen", v, "kjede-kjoring"), kjede("Styringsloggen", v.styringslogg, "kjede-styring")));
      }),
    }, "Verifiser kjedene"),
    ut,
  );
}

export async function styringsloggside(k: Kontekst, el: HTMLElement): Promise<void> {
  const rader = await k.api.get<Styringsrad[]>("/styring/styringslogg?grense=200");
  erstatt(el,
    h("h1", {}, "Styringslogg"),
    h("p", { class: "dempet" }, "Hvem som har søkt i, eksportert og verifisert loggen. Også denne visningen logges."),
    h("table", { class: "tabell kompakt", "data-testid": "styringslogg" },
      h("thead", {}, h("tr", {}, ["Tid", "Bruker", "Handling", "Detaljer", "Rader"].map((t) => h("th", {}, t)))),
      h("tbody", {}, rader.map((r) =>
        h("tr", { "data-handling": r.handling },
          h("td", {}, tid(r.tid)),
          h("td", {}, navnOgId(r.bruker, r.bruker_id)),
          h("td", {}, HANDLINGSNAVN[r.handling] ?? r.handling),
          h("td", { class: "parametre" }, Object.entries(r.detaljer).map(([a, b]) => `${a}=${Array.isArray(b) ? b.join("|") : String(b)}`).join(", ")),
          h("td", { class: "tall" }, r.antall_rader ?? ""),
        ),
      )),
    ),
  );
}
