// Avvik fra reglene. Dataansvarlig markerer dem som behandlet.
import { type Avvik, sporrestreng } from "../api";
import { REGELNAVN, brukernavn, erstatt, h, tid } from "../dom";
import { forsok, type Kontekst } from "../kontekst";
import { kjoringLenke } from "./logg";

const ALVORLIGHET: Record<string, string> = { hoy: "Høy", middels: "Middels", lav: "Lav" };

export function avvikside(k: Kontekst, el: HTMLElement): Promise<void> {
  const visning = h("select", { class: "sp-domene-velger", "aria-label": "Vis" },
    h("option", { value: "nei" }, "Ubehandlede"),
    h("option", { value: "ja" }, "Behandlede"),
    h("option", { value: "alle" }, "Alle"),
  );
  const tellerBadge = h("span", { class: "sp-teller sp-teller-annet adm-hode-badge" }, "0");
  const ut = h("div");
  const hent = (): Promise<void> =>
    forsok(k, async () => {
      const liste = await k.api.get<Avvik[]>(`/styring/avvik${sporrestreng({ behandlet: visning.value })}`);
      const hoye = liste.filter((a) => a.alvorlighet === "hoy").length;
      tellerBadge.textContent = `${String(liste.length)} avvik${hoye ? ` (${String(hoye)} høy)` : ""}`;
      tellerBadge.className = `sp-teller ${hoye ? "adm-teller-feil" : liste.length ? "sp-teller-venter" : "sp-teller-live"} adm-hode-badge`;

      erstatt(ut,
        h(
          "section",
          { class: `adm-panel ${hoye ? "adm-panel-feil" : "adm-panel-venter"}` },
          h(
            "div",
            { class: "adm-panel-hode" },
            h("div", { class: "sp-basket-tittelrad" },
              h("span", { class: `sp-dot ${hoye ? "adm-dot-feil" : "sp-dot-venter"}`, "aria-hidden": "true" }),
              h("h2", { class: "adm-panel-tittel" }, visning.value === "ja" ? "Behandlede avvik" : visning.value === "alle" ? "Alle avvik" : "Ubehandlede avvik"),
              h("span", { class: "sp-teller sp-teller-annet" }, String(liste.length)),
            ),
            h("span", { class: "adm-panel-sub" }, "Ubehandlede avvik blokkerer automatisk sletting av tilhørende loggperiode"),
          ),
          liste.length
            ? h("div", { class: "rull" },
                h("table", { class: "tabell adm-panel-tabell", "data-testid": "avvik" },
                  h("thead", {}, h("tr", {}, ["Tid", "Regel", "Alvorlighet", "Bruker", "Spørring", "Beskrivelse", "Behandling"].map((t) => h("th", {}, t)))),
                  h("tbody", {}, liste.map((a) => {
                    const kommentar = h("input", { "aria-label": "Kommentar", placeholder: "Kommentar" });
                    return h("tr", { "data-regel": a.regel },
                      h("td", {}, tid(a.tid)),
                      h("td", {}, REGELNAVN[a.regel] ?? a.regel),
                      h("td", {}, h("span", { class: `merke alvor-${a.alvorlighet}` }, ALVORLIGHET[a.alvorlighet] ?? a.alvorlighet)),
                      h("td", {}, brukernavn(a.bruker, a.bruker_id)),
                      h("td", {}, a.sporring),
                      h("td", {}, a.beskrivelse,
                        h("div", { class: "id" }, k.har("styring") ? h("a", { href: kjoringLenke(a.kjoring_id), "data-testid": "kjoring-lenke" }, a.kjoring_id) : a.kjoring_id)),
                      h("td", {},
                        a.behandlet
                          ? [`Behandlet av ${a.behandlet_av ?? ""}, ${tid(a.behandlet)}`, a.behandlet_kommentar ? h("div", { class: "dempet" }, a.behandlet_kommentar) : null]
                          : k.har("dataansvarlig")
                            ? h("div", { class: "rad" }, kommentar, h("button", {
                                type: "button",
                                class: "primar",
                                onclick: () => void forsok(k, async () => {
                                  await k.api.post(`/styring/avvik/${String(a.id)}/behandlet`, { kommentar: kommentar.value.trim() || null });
                                  k.melding("Avviket er markert som behandlet.");
                                  await hent();
                                }),
                              }, "Behandlet"))
                            : "Ikke behandlet",
                      ),
                    );
                  })),
                ),
              )
            : h("div", { class: "sp-basket-tom" }, "Ingen avvik i dette utvalget."),
        ),
      );
    });
  visning.addEventListener("change", () => void hent());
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
          h("h1", {}, "Avvik"),
          h("p", { class: "adm-ingress" }, "Automatiske regler sjekker hver kjøring for mange oppslag, oppslag utenfor arbeidstid, overvåkede nøkler og mange avviste forsøk."),
        ),
        tellerBadge,
      ),
      h("div", { class: "adm-filterkort rad" }, visning),
      ut,
    ),
  );
  return hent();
}
