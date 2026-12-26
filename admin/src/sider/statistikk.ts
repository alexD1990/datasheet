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

function kpiKort(etikett: string, verdi: string, sub: string, variant: "mork" | "live" | "venter" | "feil"): HTMLElement {
  return h(
    "div",
    { class: `adm-kpi adm-kpi-${variant}` },
    h("span", { class: "adm-kpi-etikett" }, etikett),
    h("strong", { class: "adm-kpi-verdi" }, verdi),
    h("span", { class: "adm-kpi-sub" }, sub),
  );
}

function tabell(tittel: string, undertittel: string, rader: Telling[], navn: (t: Telling) => Barn, testid: string): HTMLElement {
  const maks = Math.max(1, ...rader.map((r) => r.antall));
  return h("section", { class: "adm-panel adm-panel-mork" },
    h("div", { class: "adm-panel-hode" },
      h("div", { class: "sp-basket-tittelrad" },
        h("h2", { class: "adm-panel-tittel" }, tittel),
        h("span", { class: "sp-teller sp-teller-annet" }, String(rader.length)),
      ),
      h("span", { class: "adm-panel-sub" }, undertittel),
    ),
    rader.length
      ? h("div", { class: "rull" },
          h("table", { class: "tabell kompakt adm-panel-tabell", "data-testid": testid },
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
          ),
        )
      : h("div", { class: "sp-basket-tom" }, "Ingen kjøringer i perioden."),
  );
}

export function statistikkside(k: Kontekst, el: HTMLElement): Promise<void> {
  const fra = h("input", { type: "date", name: "fra", "aria-label": "Fra" });
  const til = h("input", { type: "date", name: "til", "aria-label": "Til" });
  const ut = h("div", { class: "adm-stack" });
  const hent = (): Promise<void> =>
    forsok(k, async () => {
      const s = await k.api.get<Statistikk>(`/styring/statistikk${sporrestreng({ fra: fra.value, til: til.value })}`);
      fra.value = s.fra;
      til.value = s.til;
      const tot = s.per_sporring.reduce((a, r) => a + r.antall, 0);
      const ok = s.per_sporring.reduce((a, r) => a + r.ok, 0);
      const avvist = s.per_sporring.reduce((a, r) => a + r.avvist, 0);
      const feil = s.per_sporring.reduce((a, r) => a + r.feil, 0);
      const okAndel = tot > 0 ? `${String(Math.round((ok / tot) * 100))} %` : "–";

      erstatt(ut,
        h("div", { class: "adm-kpi-rad" },
          kpiKort("Totalt kjøringer", String(tot), `${s.fra} – ${s.til}`, "mork"),
          kpiKort("Vellykkede (OK)", String(ok), `Suksessrate: ${okAndel}`, "live"),
          kpiKort("Avviste forsøk", String(avvist), "Manglende tilgang eller grense", "venter"),
          kpiKort("Tekniske feil", String(feil), "Tidsavbrudd eller databasefeil", "feil"),
        ),
        h("div", { class: "to" },
          tabell("Per spørring", "Mest brukte berikelser", s.per_sporring, (r) => r.navn, "per-sporring"),
          tabell("Per bruker", "Aktivitet per saksbehandler", s.per_bruker, (r) => brukernavn(r.navn, r.noekkel), "per-bruker"),
        ),
        tabell("Per uke", "Utvikling over tid", s.per_uke, (r) => r.navn.replace("-U", ", uke "), "per-uke"),
      );
    });
  const form = h("form", { class: "adm-filterkort filter rad" },
    fra,
    til,
    h("button", { class: "primar", type: "submit" }, "Vis"),
  );
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    void hent();
  });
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
          h("h1", {}, "Statistikk"),
          h("p", { class: "adm-ingress" }, "Bruksoversikt for de siste tolv ukene. Testkjøringer fra analytikere telles ikke med."),
        ),
      ),
      form,
      ut,
    ),
  );
  return hent();
}
