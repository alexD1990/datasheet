// Lister med overvåkede nøkler, f.eks. ansatte. Oppslag på dem gir avvik.
import type { OvervaketListe } from "../api";
import { erstatt, h, tid } from "../dom";
import { forsok, type Kontekst } from "../kontekst";

export async function overvaketside(k: Kontekst, el: HTMLElement): Promise<void> {
  const lister = await k.api.get<OvervaketListe[]>("/styring/overvakede-nokler");
  const last = (): Promise<void> => overvaketside(k, el);
  const liste = h("input", { name: "liste", required: true, placeholder: "F.eks. Ansatte", "aria-label": "Liste" });
  const type = h("select", { name: "nokkeltype", "aria-label": "Nøkkeltype" }, ["fnr", "orgnr", "kontonr", "regnr", "kundenr", "varenr"].map((t) => h("option", { value: t }, t)));
  const nokler = h("textarea", { name: "nokler", rows: "6", required: true, placeholder: "Én nøkkel per linje", "aria-label": "Nøkler" });

  const form = h("form", { class: "adm-panel adm-panel-live" },
    h("div", { class: "adm-panel-hode" },
      h("div", { class: "sp-basket-tittelrad" },
        h("span", { class: "sp-dot sp-dot-live", "aria-hidden": "true" }),
        h("h2", { class: "adm-panel-tittel" }, "Legg til nøkler"),
      ),
      h("span", { class: "adm-panel-sub" }, "Lagres kun som HMAC — aldri i klartekst"),
    ),
    h("div", { class: "adm-panel-skjema" },
      h("div", { class: "rad" }, liste, type),
      nokler,
      h("p", { class: "dempet" }, "Nøklene lagres ikke i klartekst, bare som HMAC med loggnøkkelen."),
      h("div", { class: "knapper" }, h("button", { class: "primar", type: "submit" }, "Legg til")),
    ),
  );
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    void forsok(k, async () => {
      const r = await k.api.post<{ lagt_til: number; fantes_fra_for: number; ugyldige: { verdi: string; grunn: string }[] }>("/styring/overvakede-nokler", {
        liste: liste.value.trim(),
        nokkeltype: type.value,
        nokler: nokler.value.split(/\r?\n/).map((s) => s.trim()).filter(Boolean),
      });
      k.melding(`${String(r.lagt_til)} lagt til, ${String(r.fantes_fra_for)} fantes fra før${r.ugyldige.length ? `, ${String(r.ugyldige.length)} ugyldige` : ""}.`, r.ugyldige.length ? "feil" : "ok");
      await last();
    });
  });

  const listePanel = h("section", { class: "adm-panel adm-panel-mork" },
    h("div", { class: "adm-panel-hode" },
      h("div", { class: "sp-basket-tittelrad" },
        h("h2", { class: "adm-panel-tittel" }, "Aktive overvåkingslister"),
        h("span", { class: "sp-teller sp-teller-annet" }, String(lister.length)),
      ),
      h("span", { class: "adm-panel-sub" }, "Oppslag på disse nøklene utløser høyprioritets-avvik"),
    ),
    lister.length
      ? h("div", { class: "rull" },
          h("table", { class: "tabell adm-panel-tabell" },
            h("thead", {}, h("tr", {}, ["Liste", "Type", "Nøkler", "Opprettet", ""].map((t) => h("th", {}, t)))),
            h("tbody", {}, lister.map((l) =>
              h("tr", {},
                h("td", {}, h("strong", {}, l.liste)),
                h("td", {}, h("span", { class: "sp-domene" }, l.nokkeltype)),
                h("td", { class: "tall" }, l.antall),
                h("td", {}, tid(l.opprettet)),
                h("td", {}, h("button", { type: "button", class: "lenke", onclick: () => void forsok(k, async () => {
                  await k.api.kall("DELETE", `/styring/overvakede-nokler/${encodeURIComponent(l.liste)}`);
                  k.melding(`Listen «${l.liste}» er slettet.`);
                  await last();
                }) }, "Slett")),
              ),
            )),
          ),
        )
      : h("div", { class: "sp-basket-tom" }, "Ingen lister opprettet ennå."),
  );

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
          h("h1", {}, "Overvåkede nøkler"),
          h("p", { class: "adm-ingress" }, "Registrer nøkler (f.eks. ansatte eller skjermede personer) som skal varsle automatisk ved oppslag."),
        ),
      ),
      listePanel,
      form,
    ),
  );
}
