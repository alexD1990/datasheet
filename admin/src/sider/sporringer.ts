// Listene: alle spørringer gruppert i status-kurver, og versjonene som venter på godkjenning.
import type { SporringOversikt } from "../api";
import { erstatt, h } from "../dom";
import type { Kontekst } from "../kontekst";

type BasketFilter = "alle" | "live" | "venter" | "utkast";

function status(s: SporringOversikt): HTMLElement[] {
  const merker: HTMLElement[] = [];
  if (s.publisert_versjon) merker.push(h("span", { class: "merke publisert" }, `Publisert v${String(s.publisert_versjon)}`));
  if (s.til_godkjenning) merker.push(h("span", { class: "merke venter" }, `v${String(s.til_godkjenning)} til godkjenning`));
  if (s.utkast) merker.push(h("span", { class: "merke utkast" }, `Utkast v${String(s.utkast)}`));
  return merker;
}

function tabell(rader: SporringOversikt[]): HTMLElement {
  if (!rader.length) return h("p", { class: "tom" }, "Ingen spørringer her.");
  return h(
    "table",
    { class: "tabell", "data-testid": "sporringer" },
    h("thead", {}, h("tr", {}, h("th", {}, "Navn"), h("th", {}, "Domene"), h("th", {}, "Status"), h("th", { class: "tall" }, "Tilganger"))),
    h(
      "tbody",
      {},
      rader.map((s) =>
        h(
          "tr",
          {},
          h("td", {}, h("a", { href: `#/sporring/${String(s.id)}` }, s.navn), h("div", { class: "dempet" }, s.beskrivelse)),
          h("td", {}, s.domene ?? ""),
          h("td", {}, status(s)),
          h("td", { class: "tall" }, s.antall_tilganger),
        ),
      ),
    ),
  );
}

function sporringskort(s: SporringOversikt, hovedStatus: "live" | "venter" | "utkast" | "annet"): HTMLElement {
  const tilgangTekst =
    s.antall_tilganger === 0
      ? "Ingen tilganger ennå"
      : s.antall_tilganger === 1
        ? "1 tilgangsgruppe"
        : `${String(s.antall_tilganger)} tilgangsgrupper`;

  const merker: HTMLElement[] = [];
  if (s.publisert_versjon) {
    merker.push(h("span", { class: "sp-merke sp-merke-live" }, `Live v${String(s.publisert_versjon)}`));
  }
  if (s.til_godkjenning) {
    merker.push(h("span", { class: "sp-merke sp-merke-venter" }, `v${String(s.til_godkjenning)} til godkjenning`));
  }
  if (s.utkast) {
    merker.push(h("span", { class: "sp-merke sp-merke-utkast" }, `Utkast v${String(s.utkast)}`));
  }

  return h(
    "a",
    { class: `sp-kort sp-kort-${hovedStatus}`, href: `#/sporring/${String(s.id)}` },
    h(
      "div",
      { class: "sp-kort-topp" },
      s.domene
        ? h("span", { class: "sp-domene" }, s.domene)
        : h("span", { class: "sp-domene sp-domene-tom" }, "Uten domene"),
      h("div", { class: "sp-merker" }, ...merker),
    ),
    h("div", { class: "sp-kort-tittel" }, s.navn),
    h("p", { class: "sp-kort-besk" }, s.beskrivelse || "Ingen beskrivelse lagt til."),
    h(
      "div",
      { class: "sp-kort-bunn" },
      h("span", { class: s.antall_tilganger > 0 ? "sp-tilgang aktiv" : "sp-tilgang" }, tilgangTekst),
      h("span", { class: "sp-aapne" }, "Åpne →"),
    ),
  );
}

function lagBasket(
  variant: "live" | "venter" | "utkast" | "annet",
  tittel: string,
  undertittel: string,
  rader: SporringOversikt[],
  tomTekst: string,
): HTMLElement {
  return h(
    "section",
    { class: `sp-basket sp-basket-${variant}`, "data-basket": variant },
    h(
      "div",
      { class: "sp-basket-hode" },
      h(
        "div",
        { class: "sp-basket-tittelrad" },
        h("span", { class: `sp-dot sp-dot-${variant}`, "aria-hidden": "true" }),
        h("h2", { class: "sp-basket-tittel" }, tittel),
        h("span", { class: `sp-teller sp-teller-${variant}` }, String(rader.length)),
      ),
      h("span", { class: "sp-basket-sub" }, undertittel),
    ),
    rader.length
      ? h("div", { class: "sp-grid" }, rader.map((s) => sporringskort(s, variant)))
      : h("div", { class: "sp-basket-tom" }, tomTekst),
  );
}

export async function sporringsliste(k: Kontekst, el: HTMLElement): Promise<void> {
  const filter = h("input", {
    type: "search",
    class: "sp-sok-input",
    placeholder: "Søk på navn, beskrivelse eller domene…",
    "aria-label": "Filtrer spørringer",
  });
  const domeneVelger = h("select", { class: "sp-domene-velger", "aria-label": "Filtrer på domene" },
    h("option", { value: "" }, "Alle domener"),
  );
  const pillerBoks = h("div", { class: "sp-piller" });
  const innhold = h("div", { class: "sp-baskets", "data-testid": "sporringer" });

  erstatt(
    el,
    h(
      "div",
      { class: "sp-side" },
      h(
        "div",
        { class: "overskrift sp-hode" },
        h(
          "div",
          {},
          h("h1", {}, "Spørringer"),
          h("p", { class: "sp-ingress" }, "Oversikt over publiserte API-berikelser, versjoner til godkjenning og utkast under arbeid."),
        ),
        k.har("analytiker") ? h("a", { class: "knapp primar", href: "#/ny" }, "+ Ny spørring") : null,
      ),
      h(
        "div",
        { class: "sp-verktoylinje" },
        h("div", { class: "sp-sok-rad" }, filter, domeneVelger),
        pillerBoks,
      ),
      innhold,
    ),
  );

  const alle = await k.api.get<SporringOversikt[]>("/admin/sporringer");
  let aktivtFilter: BasketFilter = "alle";

  // Fyll domene-velger med unike domener.
  const domener = Array.from(new Set(alle.map((s) => s.domene).filter((d): d is string => Boolean(d)))).sort((a, b) =>
    a.localeCompare(b, "nb"),
  );
  for (const d of domener) {
    domeneVelger.appendChild(h("option", { value: d }, d));
  }

  const tegn = (): void => {
    const sok = filter.value.trim().toLowerCase();
    const valgtDomene = domeneVelger.value;

    const filtrert = alle.filter((s) => {
      if (valgtDomene && s.domene !== valgtDomene) return false;
      if (!sok) return true;
      return `${s.navn} ${s.beskrivelse} ${s.domene ?? ""}`.toLowerCase().includes(sok);
    });

    const live = filtrert.filter((s) => s.publisert_versjon !== null);
    const venter = filtrert.filter((s) => s.til_godkjenning !== null);
    const utkast = filtrert.filter((s) => s.utkast !== null);
    const annet = filtrert.filter((s) => s.publisert_versjon === null && s.til_godkjenning === null && s.utkast === null);

    const lagPille = (id: BasketFilter, etikett: string, antall: number, dotKlasse?: string): HTMLElement =>
      h(
        "button",
        {
          type: "button",
          class: `sp-pille${aktivtFilter === id ? " aktiv" : ""}`,
          onClick: () => {
            aktivtFilter = id;
            tegn();
          },
        },
        dotKlasse ? h("span", { class: `sp-dot ${dotKlasse}`, "aria-hidden": "true" }) : null,
        etikett,
        h("span", { class: "sp-pille-tall" }, String(antall)),
      );

    erstatt(
      pillerBoks,
      lagPille("alle", "Alle", filtrert.length),
      lagPille("live", "Kjører live", live.length, "sp-dot-live"),
      lagPille("venter", "Til godkjenning", venter.length, "sp-dot-venter"),
      lagPille("utkast", "Utkast", utkast.length, "sp-dot-utkast"),
    );

    const harSok = Boolean(sok || valgtDomene);
    const seksjoner: HTMLElement[] = [];

    if (aktivtFilter === "alle" || aktivtFilter === "live") {
      if (!harSok || live.length > 0 || aktivtFilter === "live") {
        seksjoner.push(
          lagBasket(
            "live",
            "Kjører live",
            "Publiserte og godkjente spørringer tilgjengelige for saksbehandlere",
            live,
            harSok ? "Ingen publiserte spørringer matcher søket." : "Ingen publiserte spørringer ennå.",
          ),
        );
      }
    }

    if (aktivtFilter === "alle" || aktivtFilter === "venter") {
      if (!harSok || venter.length > 0 || aktivtFilter === "venter") {
        seksjoner.push(
          lagBasket(
            "venter",
            "Til godkjenning",
            "Venter på gjennomgang og godkjenning fra dataansvarlig (fireøyneprinsippet)",
            venter,
            harSok ? "Ingen spørringer til godkjenning matcher søket." : "Ingen spørringer venter på godkjenning akkurat nå.",
          ),
        );
      }
    }

    if (aktivtFilter === "alle" || aktivtFilter === "utkast") {
      if (!harSok || utkast.length > 0 || aktivtFilter === "utkast") {
        seksjoner.push(
          lagBasket(
            "utkast",
            "Utkast",
            "Under utvikling og testing — ikke publisert til brukere ennå",
            utkast,
            harSok ? "Ingen utkast matcher søket." : "Ingen aktive utkast.",
          ),
        );
      }
    }

    if (aktivtFilter === "alle" && annet.length > 0) {
      seksjoner.push(
        lagBasket("annet", "Øvrige", "Arkiverte eller avviste spørringer uten aktiv versjon", annet, ""),
      );
    }

    if (!seksjoner.length) {
      erstatt(
        innhold,
        h(
          "div",
          { class: "sp-tom-tilstand" },
          h("strong", {}, "Ingen spørringer funnet"),
          h("p", { class: "dempet" }, "Prøv å endre søkeordet eller velg et annet domene."),
        ),
      );
      return;
    }

    erstatt(innhold, ...seksjoner);
  };

  filter.addEventListener("input", tegn);
  domeneVelger.addEventListener("change", tegn);
  tegn();
}

export async function godkjenningsliste(k: Kontekst, el: HTMLElement): Promise<void> {
  const alle = await k.api.get<SporringOversikt[]>("/admin/sporringer");
  const venter = alle.filter((s) => s.til_godkjenning);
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
          h("h1", {}, "Til godkjenning"),
          h("p", { class: "adm-ingress" }, "Versjoner sendt fra analytiker for gjennomgang. Fireøyneprinsippet hindrer at du godkjenner egne utkast."),
        ),
        h("span", { class: "sp-teller sp-teller-venter adm-hode-badge" }, `${String(venter.length)} venter`),
      ),
      h(
        "section",
        { class: "adm-panel adm-panel-venter" },
        h(
          "div",
          { class: "adm-panel-hode" },
          h("div", { class: "sp-basket-tittelrad" },
            h("span", { class: "sp-dot sp-dot-venter", "aria-hidden": "true" }),
            h("h2", { class: "adm-panel-tittel" }, "Innsendte versjoner"),
          ),
          h("span", { class: "adm-panel-sub" }, "Klikk på en spørring for å inspisere SQL, testkjøring og tilgangsgrupper"),
        ),
        h("div", { class: "adm-panel-kropp" }, tabell(venter)),
      ),
    ),
  );
}
