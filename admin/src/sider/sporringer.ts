// Listene: alle spørringer, og versjonene som venter på godkjenning.
import type { SporringOversikt } from "../api";
import { erstatt, h } from "../dom";
import type { Kontekst } from "../kontekst";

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

export async function sporringsliste(k: Kontekst, el: HTMLElement): Promise<void> {
  const filter = h("input", { type: "search", placeholder: "Filtrer på navn eller domene", "aria-label": "Filtrer" });
  const liste = h("div");
  erstatt(
    el,
    h("div", { class: "overskrift" },
      h("h1", {}, "Spørringer"),
      k.har("analytiker") ? h("a", { class: "knapp primar", href: "#/ny" }, "Ny spørring") : null,
    ),
    filter,
    liste,
  );
  const alle = await k.api.get<SporringOversikt[]>("/admin/sporringer");
  const tegn = (): void => {
    const f = filter.value.trim().toLowerCase();
    erstatt(liste, tabell(alle.filter((s) => !f || `${s.navn} ${s.domene ?? ""}`.toLowerCase().includes(f))));
  };
  filter.addEventListener("input", tegn);
  tegn();
}

export async function godkjenningsliste(k: Kontekst, el: HTMLElement): Promise<void> {
  const alle = await k.api.get<SporringOversikt[]>("/admin/sporringer");
  erstatt(
    el,
    h("h1", {}, "Til godkjenning"),
    h("p", { class: "dempet" }, "Versjoner som er sendt til godkjenning. Du kan ikke godkjenne en versjon du har laget selv."),
    tabell(alle.filter((s) => s.til_godkjenning)),
  );
}
