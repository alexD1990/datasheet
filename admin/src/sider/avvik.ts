// Avvik fra reglene. Dataansvarlig markerer dem som behandlet.
import { type Avvik, sporrestreng } from "../api";
import { REGELNAVN, brukernavn, erstatt, h, tid } from "../dom";
import { forsok, type Kontekst } from "../kontekst";
import { kjoringLenke } from "./logg";

const ALVORLIGHET: Record<string, string> = { hoy: "Høy", middels: "Middels", lav: "Lav" };

export function avvikside(k: Kontekst, el: HTMLElement): Promise<void> {
  const visning = h("select", { "aria-label": "Vis" },
    h("option", { value: "nei" }, "Ubehandlede"),
    h("option", { value: "ja" }, "Behandlede"),
    h("option", { value: "alle" }, "Alle"),
  );
  const ut = h("div");
  const hent = (): Promise<void> =>
    forsok(k, async () => {
      const liste = await k.api.get<Avvik[]>(`/styring/avvik${sporrestreng({ behandlet: visning.value })}`);
      erstatt(ut,
        liste.length
          ? h("table", { class: "tabell", "data-testid": "avvik" },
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
                    // Lenke til kjøringen i loggen (styring leser loggen; andre ser bare ID-en).
                    h("div", { class: "id" }, k.har("styring") ? h("a", { href: kjoringLenke(a.kjoring_id), "data-testid": "kjoring-lenke" }, a.kjoring_id) : a.kjoring_id)),
                  h("td", {},
                    a.behandlet
                      ? [`Behandlet av ${a.behandlet_av ?? ""}, ${tid(a.behandlet)}`, a.behandlet_kommentar ? h("div", { class: "dempet" }, a.behandlet_kommentar) : null]
                      : k.har("dataansvarlig")
                        ? h("div", { class: "rad" }, kommentar, h("button", {
                            type: "button",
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
            )
          : h("p", { class: "dempet" }, "Ingen avvik."),
      );
    });
  visning.addEventListener("change", () => void hent());
  erstatt(el,
    h("h1", {}, "Avvik"),
    h("p", { class: "dempet" }, "Reglene kjøres etter hver kjøring: mange oppslag, oppslag utenfor arbeidstid, oppslag på overvåkede nøkler og mange avviste forsøk."),
    h("div", { class: "rad" }, visning),
    ut,
  );
  return hent();
}
