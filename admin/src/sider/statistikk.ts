// Antall kjøringer per spørring, bruker og uke. Testkjøringer telles ikke.
import { type Statistikk, type Telling, sporrestreng } from "../api";
import { type Barn, brukernavn, erstatt, h } from "../dom";
import { forsok, type Kontekst } from "../kontekst";

// Bredden settes med CSSOM, ikke style-attributtet, så CSP-en kan forby inline stil.
function stolpe(andel: number): HTMLElement {
  const s = h("span");
  s.style.width = `${String(Math.round(andel * 100))}%`;
  return s;
}

function tabell(tittel: string, rader: Telling[], navn: (t: Telling) => Barn, testid: string): HTMLElement {
  const maks = Math.max(1, ...rader.map((r) => r.antall));
  return h("section", { class: "kort" },
    h("h2", {}, tittel),
    rader.length
      ? h("table", { class: "tabell kompakt", "data-testid": testid },
          h("thead", {}, h("tr", {}, h("th", {}, ""), h("th", { class: "tall" }, "Kjøringer"), h("th", { class: "tall" }, "OK"), h("th", { class: "tall" }, "Avvist"), h("th", { class: "tall" }, "Feil"), h("th", {}, ""))),
          h("tbody", {}, rader.map((r) =>
            h("tr", {},
              h("td", {}, navn(r)),
              h("td", { class: "tall" }, r.antall),
              h("td", { class: "tall" }, r.ok),
              h("td", { class: "tall" }, r.avvist),
              h("td", { class: "tall" }, r.feil),
              h("td", { class: "stolpe" }, stolpe(r.antall / maks)),
            ),
          )),
        )
      : h("p", { class: "dempet" }, "Ingen kjøringer i perioden."),
  );
}

export function statistikkside(k: Kontekst, el: HTMLElement): Promise<void> {
  const fra = h("input", { type: "date", name: "fra", "aria-label": "Fra" });
  const til = h("input", { type: "date", name: "til", "aria-label": "Til" });
  const ut = h("div");
  const hent = (): Promise<void> =>
    forsok(k, async () => {
      const s = await k.api.get<Statistikk>(`/styring/statistikk${sporrestreng({ fra: fra.value, til: til.value })}`);
      fra.value = s.fra;
      til.value = s.til;
      erstatt(ut,
        h("div", { class: "to" },
          tabell("Per spørring", s.per_sporring, (r) => r.navn, "per-sporring"),
          tabell("Per bruker", s.per_bruker, (r) => brukernavn(r.navn, r.noekkel), "per-bruker"),
        ),
        tabell("Per uke", s.per_uke, (r) => r.navn.replace("-U", ", uke "), "per-uke"),
      );
    });
  const form = h("form", { class: "kort filter rad" }, fra, til, h("button", { class: "primar", type: "submit" }, "Vis"));
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    void hent();
  });
  erstatt(el, h("h1", {}, "Statistikk"), h("p", { class: "dempet" }, "Standard er de siste tolv ukene. Testkjøringer er ikke med."), form, ut);
  return hent();
}
