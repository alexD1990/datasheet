// Søk i revisjonsloggen og eksport til CSV. Hvert søk og hver eksport logges i styringsloggen.
import { type Loggside, sporrestreng } from "../api";
import { STATUSNAVN, antall, brukernavn, erstatt, h, tid, visVerdi } from "../dom";
import { forsok, type Kontekst } from "../kontekst";

/** Parametrene i loggen som kort tekst, f.eks. «nokler=3 stk., fra=2024-01-01». Tomme verdier vises som «–». */
export function parametertekst(p: Record<string, unknown>): string {
  return Object.entries(p)
    .map(([k, v]) => (Array.isArray(v) && v.length > 3 ? `${k}=${String(v.length)} stk.` : `${k}=${visVerdi(v)}`))
    .join(", ");
}

/** Lenken til én kjøring i loggen. */
export const kjoringLenke = (id: string): string => `#/logg/${id}`;

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export function lastNed(navn: string, data: Blob): void {
  const url = URL.createObjectURL(data);
  const a = h("a", { href: url, download: navn });
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => {
    URL.revokeObjectURL(url);
  }, 10_000);
}

function statusMerke(kode: string): HTMLElement {
  const kl =
    kode === "ok"
      ? "sp-merke sp-merke-live"
      : kode === "avvist"
        ? "sp-merke sp-merke-venter"
        : "sp-merke adm-merke-feil";
  return h("span", { class: kl }, STATUSNAVN[kode] ?? kode);
}

export function loggside(k: Kontekst, el: HTMLElement, _id?: number, kjoring?: string): void {
  let kjoringId = kjoring && UUID.test(kjoring) ? kjoring.toLowerCase() : "";
  const bruker = h("input", { name: "bruker", placeholder: "Bruker eller bruker-ID", "aria-label": "Bruker" });
  const sporring = h("input", { name: "sporring_id", type: "number", min: "1", placeholder: "Spørrings-ID", "aria-label": "Spørrings-ID" });
  const nokkel = h("input", { name: "nokkel", placeholder: "Nøkkel, f.eks. fødselsnummer", "aria-label": "Nøkkel" });
  const fra = h("input", { name: "fra", type: "date", "aria-label": "Fra" });
  const til = h("input", { name: "til", type: "date", "aria-label": "Til" });
  const status = h("select", { name: "status", "aria-label": "Status" },
    h("option", { value: "" }, "Alle statuser"),
    ["ok", "avvist", "feil", "tidsavbrudd"].map((s) => h("option", { value: s }, STATUSNAVN[s] ?? s)),
  );
  const test = h("select", { name: "test", "aria-label": "Testkjøringer" },
    h("option", { value: "" }, "Med testkjøringer"),
    h("option", { value: "false" }, "Uten testkjøringer"),
    h("option", { value: "true" }, "Bare testkjøringer"),
  );
  const resultat = h("div");
  let side = 1;
  const filter = (): Record<string, string> => ({
    bruker: bruker.value.trim(),
    sporring_id: sporring.value,
    nokkel: nokkel.value.trim(),
    fra: fra.value,
    til: til.value,
    status: status.value,
    test: test.value,
    kjoring_id: kjoringId,
  });
  const kjoringInfo = h("p", { class: "melding", "data-testid": "kjoring-filter", hidden: !kjoringId });
  const visKjoringInfo = (): void => {
    kjoringInfo.hidden = !kjoringId;
    erstatt(kjoringInfo, "Viser bare kjøringen ", h("code", {}, kjoringId), ". ",
      h("button", { type: "button", class: "lenke", onclick: () => {
        kjoringId = "";
        history.replaceState(null, "", "#/logg");
        visKjoringInfo();
        side = 1;
        void sok();
      } }, "Vis alle"));
  };

  const sok = (): Promise<void> =>
    forsok(k, async () => {
      const r = await k.api.get<Loggside>(`/styring/logg${sporrestreng({ ...filter(), side, per_side: 50 })}`);
      const sider = Math.max(1, Math.ceil(r.totalt / r.per_side));
      erstatt(
        resultat,
        h(
          "section",
          { class: "adm-panel adm-panel-mork" },
          h(
            "div",
            { class: "adm-panel-hode" },
            h("div", { class: "sp-basket-tittelrad" },
              h("span", { class: "sp-dot sp-dot-live", "aria-hidden": "true" }),
              h("h2", { class: "adm-panel-tittel" }, "Søkeresultat"),
              h("span", { class: "sp-teller sp-teller-annet" }, String(r.totalt)),
            ),
            h("span", { class: "adm-panel-sub", "data-testid": "treff" }, `${antall(r.totalt, "kjøring", "kjøringer")}. Side ${String(r.side)} av ${String(sider)}.`),
          ),
          h(
            "div",
            { class: "rull" },
            h("table", { class: "tabell kompakt adm-panel-tabell", "data-testid": "logg" },
              h("thead", {}, h("tr", {}, ["Tid", "Bruker", "Spørring", "Status", "Formål", "Parametre", "Rader", "Kjøring"].map((t) => h("th", {}, t)))),
              h("tbody", {}, r.rader.map((x) =>
                h("tr", { class: x.test ? "test" : "" },
                  h("td", {}, tid(x.tid)),
                  h("td", {}, brukernavn(x.bruker, x.bruker_id)),
                  h("td", {}, `${x.sporring} v${String(x.versjon)}`),
                  h("td", {}, statusMerke(x.status), x.test ? h("span", { class: "merke test" }, "Test") : null, x.grunn ? h("div", { class: "dempet" }, x.grunn) : null),
                  h("td", {}, x.formaal ?? ""),
                  h("td", { class: "parametre" }, parametertekst(x.parametre)),
                  h("td", { class: "tall" }, x.antall_rader ?? ""),
                  h("td", { class: "id" }, x.kjoring_id),
                ),
              )),
            ),
          ),
          h("div", { class: "adm-panel-bunn" },
            h("div", { class: "knapper" },
              h("button", { type: "button", disabled: side <= 1, onclick: () => { side--; void sok(); } }, "Forrige"),
              h("button", { type: "button", disabled: side >= sider, onclick: () => { side++; void sok(); } }, "Neste"),
            ),
          ),
        ),
      );
    });

  const form = h("form", { class: "adm-filterkort filter" },
    h("div", { class: "rad" }, bruker, sporring, nokkel),
    h("div", { class: "rad" }, fra, til, status, test),
    h("div", { class: "adm-filter-bunn" },
      h("div", { class: "knapper" },
        h("button", { class: "primar", type: "submit" }, "Søk"),
        h("button", {
          type: "button",
          onclick: () =>
            void forsok(k, async () => {
              const f = await k.api.fil(`/styring/logg.csv${sporrestreng(filter())}`);
              lastNed(f.navn, f.data);
              k.melding(`Eksportert til ${f.navn}. Eksporten er logget.`);
            }),
        }, "Eksporter CSV"),
      ),
      h("span", { class: "adm-panel-sub" }, "Søk og eksport logges i styringsloggen med filteret du brukte."),
    ),
  );
  visKjoringInfo();
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    side = 1;
    void sok();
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
          h("h1", {}, "Revisjonslogg"),
          h("p", { class: "adm-ingress" }, "Fullstendig, uforanderlig oppslagslogg over hvem som hentet hvilke data, når og med hvilket formål."),
        ),
      ),
      kjoringInfo,
      form,
      resultat,
    ),
  );
  if (kjoringId) void sok();
}
