// Én spørring: utkast med SQL-editor, testkjøring, sending, godkjenning og tilganger.
import type { Gruppe, Kobling, Parameter, Sporring, Testresultat, Versjon, VersjonInn } from "../api";
import { HENDELSESNAVN, STATUSNAVN, antall, brukernavn, erstatt, h, navnOgId, tid } from "../dom";
import { forsok, type Kontekst } from "../kontekst";
import { lagSqlEditor, parameternavn } from "../sql-editor";

const PARAMETERTYPER = ["tekst", "tall", "dato", "fnr", "orgnr", "kontonr", "regnr", "kundenr", "varenr"] as const;
const NOKKELTYPER = ["fnr", "orgnr", "kontonr", "regnr", "kundenr", "varenr"] as const;
const DATAKLASSER = ["intern", "personopplysninger"];

// --- skjema for en versjon ---

interface Versjonsskjema {
  el: HTMLElement;
  verdi(): VersjonInn;
}

function velg(navn: string, valg: readonly (readonly [string, string])[], valgt: string, attr: Record<string, string> = {}): HTMLSelectElement {
  const s = h("select", { name: navn, ...attr }, valg.map(([v, t]) => h("option", { value: v }, t)));
  s.value = valgt;
  return s;
}

function felt(etikett: string, kontroll: HTMLElement, hjelp?: string): HTMLElement {
  return h("label", { class: "felt" }, h("span", {}, etikett), kontroll, hjelp ? h("small", { class: "dempet" }, hjelp) : null);
}

function versjonsskjema(start: VersjonInn, koblinger: Kobling[], lesebeskyttet = false): Versjonsskjema {
  const kobling = velg("kobling", koblinger.map((x) => [String(x.id), `${x.navn} (${x.dialekt})`] as const), String(start.kobling_id));
  const dataklasse = h("input", { name: "dataklasse", list: "dataklasser", value: start.dataklasse, required: true });
  const nokkeltype = velg(
    "inn_nokkeltype",
    [["", "Ingen – parameterskjema"], ...NOKKELTYPER.map((t) => [t, `Berikelse på ${t}`] as const)],
    start.inn_nokkeltype ?? "",
  );
  const parametere: Parameter[] = start.parametere.map((p) => ({ ...p }));
  const paramliste = h("tbody");
  const editor = lagSqlEditor(start.sql, lesebeskyttet);

  const tegnParametere = (): void => {
    erstatt(
      paramliste,
      parametere.length
        ? parametere.map((p, i) =>
            h(
              "tr",
              { "data-parameter": p.navn },
              h("td", {}, h("input", { "aria-label": "Navn", value: p.navn, disabled: lesebeskyttet, oninput: (e: Event) => (p.navn = (e.target as HTMLInputElement).value.trim()) })),
              h("td", {}, (() => {
                const s = velg("type", PARAMETERTYPER.map((t) => [t, t] as const), p.type, { "aria-label": "Type" });
                s.disabled = lesebeskyttet;
                s.addEventListener("change", () => (p.type = s.value));
                return s;
              })()),
              h("td", {}, h("input", { type: "checkbox", "aria-label": "Påkrevd", checked: p.pakrevd, disabled: lesebeskyttet, onchange: (e: Event) => (p.pakrevd = (e.target as HTMLInputElement).checked) })),
              h("td", {}, h("input", { type: "checkbox", "aria-label": "Liste", checked: p.er_liste, disabled: lesebeskyttet, onchange: (e: Event) => (p.er_liste = (e.target as HTMLInputElement).checked) })),
              h("td", {}, h("input", { "aria-label": "Beskrivelse", value: p.beskrivelse, disabled: lesebeskyttet, oninput: (e: Event) => (p.beskrivelse = (e.target as HTMLInputElement).value) })),
              h("td", {}, lesebeskyttet ? null : h("button", { type: "button", class: "lenke", onclick: () => { parametere.splice(i, 1); tegnParametere(); } }, "Fjern")),
            ),
          )
        : h("tr", {}, h("td", { colspan: "6", class: "dempet" }, "Ingen parametere.")),
    );
  };
  tegnParametere();

  for (const k of [kobling, dataklasse, nokkeltype]) (k as HTMLInputElement).disabled = lesebeskyttet;

  const el = h(
    "div",
    { class: "versjonsskjema" },
    h("datalist", { id: "dataklasser" }, DATAKLASSER.map((d) => h("option", { value: d }))),
    h("div", { class: "rad" },
      felt("Kobling", kobling),
      felt("Dataklasse", dataklasse, "Må være tillatt hos kunden for å kunne godkjennes."),
      felt("Type", nokkeltype, "Berikelse: SQL-en får nøklene som :nokler og returnerer kolonnen nokkel."),
    ),
    h("div", { class: "felt" }, h("span", {}, "SQL"), editor.el, h("small", { class: "dempet" }, "Én SELECT- eller WITH-setning. Parametere skrives :navn og bindes alltid.")),
    h("div", { class: "felt" },
      h("span", {}, "Parametere"),
      h("table", { class: "tabell kompakt" },
        h("thead", {}, h("tr", {}, ["Navn", "Type", "Påkrevd", "Liste", "Beskrivelse", ""].map((t) => h("th", {}, t)))),
        paramliste,
      ),
      lesebeskyttet
        ? null
        : h("div", { class: "knapper" },
            h("button", {
              type: "button",
              onclick: () => {
                for (const n of parameternavn(editor.verdi())) {
                  if (!parametere.some((p) => p.navn === n)) parametere.push({ navn: n, type: "tekst", pakrevd: true, er_liste: false, beskrivelse: "" });
                }
                tegnParametere();
              },
            }, "Hent parametere fra SQL-en"),
            h("button", { type: "button", onclick: () => { parametere.push({ navn: "", type: "tekst", pakrevd: true, er_liste: false, beskrivelse: "" }); tegnParametere(); } }, "Legg til parameter"),
          ),
    ),
  );
  return {
    el,
    verdi: () => ({
      sql: editor.verdi(),
      kobling_id: Number(kobling.value),
      dataklasse: dataklasse.value.trim(),
      inn_nokkeltype: nokkeltype.value || null,
      parametere: parametere.map((p) => ({ ...p })),
    }),
  };
}

// --- testkjøring ---

function deltListe(tekst: string): string[] {
  return tekst.split(/[\n,;]/).map((s) => s.trim()).filter(Boolean);
}

export function celletekst(v: unknown): string {
  if (v === null || v === undefined) return "";
  if (typeof v === "string") return v;
  if (typeof v === "number" || typeof v === "boolean" || typeof v === "bigint") return v.toString();
  return JSON.stringify(v);
}

function resultattabell(r: Testresultat): HTMLElement {
  return h(
    "div",
    { class: "rull" },
    h(
      "table",
      { class: "tabell kompakt", "data-testid": "testresultat" },
      h("thead", {}, h("tr", {}, r.kolonner.map((k) => h("th", {}, k)))),
      h("tbody", {}, r.rader.map((rad) => h("tr", {}, rad.map((v) => h("td", {}, celletekst(v)))))),
    ),
  );
}

function testpanel(k: Kontekst, versjon: Versjon): HTMLElement {
  const nokler = versjon.inn_nokkeltype
    ? h("textarea", { rows: "4", name: "nokler", placeholder: "Én nøkkel per linje", "aria-label": "Nøkler" })
    : null;
  const inputs = versjon.parametere.map((p) => ({
    p,
    el: h("input", { name: p.navn, "aria-label": p.navn, placeholder: p.er_liste ? "Verdier skilt med komma" : p.type }),
  }));
  const ut = h("div", { class: "testut" });
  const knapp = h("button", { type: "button" }, "Testkjør");
  knapp.addEventListener("click", () =>
    void forsok(k, async () => {
      knapp.disabled = true;
      try {
        const parametre: Record<string, unknown> = {};
        for (const { p, el } of inputs) {
          const v = el.value.trim();
          if (!v) continue;
          parametre[p.navn] = p.er_liste ? deltListe(v) : v;
        }
        const r = await k.api.post<Testresultat>(`/admin/versjoner/${String(versjon.id)}/test`, {
          parametre,
          ...(nokler ? { nokler: deltListe(nokler.value) } : {}),
        });
        erstatt(
          ut,
          h("p", { class: "dempet", "data-testid": "testinfo" },
            `Testkjøring: ${antall(r.antall_rader, "rad", "rader")}${r.avkortet ? " (avkortet)" : ""}. Logget som test, kjøring ${r.kjoring_id}.`),
          r.advarsler.length
            ? h("ul", { class: "advarsler", "data-testid": "advarsler" }, r.advarsler.map((a) => h("li", {}, a)))
            : null,
          r.ugyldige_nokler?.length
            ? h("p", { class: "melding feil" }, `Ugyldige nøkler: ${r.ugyldige_nokler.map((n) => `${n.verdi} (${n.grunn})`).join(", ")}`)
            : null,
          resultattabell(r),
        );
      } finally {
        knapp.disabled = false;
      }
    }),
  );
  return h(
    "section",
    { class: "kort", "data-testid": "testpanel" },
    h("h2", {}, "Testkjøring"),
    h("p", { class: "dempet" }, "Kjører versjonen med lav radgrense. Kjøringen logges og merkes som test."),
    nokler ? felt(`Nøkler (${versjon.inn_nokkeltype ?? ""})`, nokler) : null,
    inputs.map(({ p, el }) => felt(`${p.navn}${p.pakrevd ? "" : " (valgfri)"}`, el, p.beskrivelse || undefined)),
    h("div", { class: "knapper" }, knapp),
    ut,
  );
}

// --- grupper ---

function gruppeliste(start: Gruppe[]): { el: HTMLElement; verdi(): Gruppe[] } {
  const grupper = start.map((g) => ({ ...g }));
  const liste = h("div");
  const tegn = (): void => {
    erstatt(
      liste,
      grupper.map((g, i) =>
        h("div", { class: "rad" },
          h("input", { "aria-label": "Gruppe-ID", placeholder: "Gruppe-ID (objekt-ID i Entra)", value: g.ad_gruppe, oninput: (e: Event) => (g.ad_gruppe = (e.target as HTMLInputElement).value.trim()) }),
          h("input", { "aria-label": "Visningsnavn", placeholder: "Visningsnavn", value: g.visningsnavn, oninput: (e: Event) => (g.visningsnavn = (e.target as HTMLInputElement).value) }),
          h("button", { type: "button", class: "lenke", onclick: () => { grupper.splice(i, 1); tegn(); } }, "Fjern"),
        ),
      ),
      h("button", { type: "button", onclick: () => { grupper.push({ ad_gruppe: "", visningsnavn: "" }); tegn(); } }, "Legg til gruppe"),
    );
  };
  tegn();
  return { el: liste, verdi: () => grupper.filter((g) => g.ad_gruppe) };
}

// --- sidene ---

export async function nySporring(k: Kontekst, el: HTMLElement): Promise<void> {
  const koblinger = await k.api.get<Kobling[]>("/admin/koblinger");
  if (!koblinger.length) {
    erstatt(el, h("p", { class: "melding feil" }, "Det finnes ingen koblinger. Be driften legge inn en kobling til datavarehuset."));
    return;
  }
  const navn = h("input", { name: "navn", required: true, maxlength: "200" });
  const beskrivelse = h("textarea", { name: "beskrivelse", rows: "2", maxlength: "2000" });
  const domene = h("input", { name: "domene", maxlength: "100" });
  const first = koblinger[0];
  const skjema = versjonsskjema(
    { sql: "SELECT\nFROM\nWHERE", kobling_id: first ? first.id : 0, dataklasse: "intern", inn_nokkeltype: null, parametere: [] },
    koblinger,
  );
  const lagre = h("button", { class: "primar", type: "submit" }, "Lag utkast");
  const form = h(
    "form",
    { class: "kort" },
    h("h1", {}, "Ny spørring"),
    felt("Navn", navn, "Saksbehandlerne ser navnet i Excel."),
    felt("Beskrivelse", beskrivelse),
    felt("Domene", domene),
    skjema.el,
    h("div", { class: "knapper" }, lagre),
  );
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    void forsok(k, async () => {
      const r = await k.api.post<{ sporring_id: number }>("/admin/sporringer", {
        navn: navn.value.trim(),
        beskrivelse: beskrivelse.value.trim(),
        domene: domene.value.trim() || null,
        ...skjema.verdi(),
      });
      k.melding("Utkastet er lagret. Testkjør det før du sender det til godkjenning.");
      k.naviger(`sporring/${String(r.sporring_id)}`);
    });
  });
  erstatt(el, form);
}

function sisteSending(s: Sporring, versjonId: number): { grupper: Gruppe[]; kommentar: string | null; bruker: string } | null {
  const sendt = s.hendelser.filter((x) => x.versjon_id === versjonId && x.hendelse === "sendt").at(-1);
  return sendt ? { grupper: sendt.foreslatte_grupper, kommentar: sendt.begrunnelse, bruker: sendt.bruker || sendt.bruker_id } : null;
}

export async function sporringside(k: Kontekst, el: HTMLElement, id: number): Promise<void> {
  const [s, koblinger] = await Promise.all([
    k.api.get<Sporring>(`/admin/sporringer/${String(id)}`),
    k.api.get<Kobling[]>("/admin/koblinger"),
  ]);
  const last = (): Promise<void> => sporringside(k, el, id);
  const v = (status: string): Versjon | undefined => s.versjoner.find((x) => x.status === status);
  const utkast = v("utkast");
  const venter = v("til_godkjenning");
  const publisert = v("publisert");
  const handling = (sti: string, innhold: unknown, ok: string) => (): void =>
    void forsok(k, async () => {
      await k.api.post(sti, innhold);
      k.melding(ok);
      await last();
    });

  const deler: HTMLElement[] = [];

  // Utkast: analytikeren redigerer, tester og sender.
  if (utkast) {
    const kan = k.har("analytiker");
    const skjema = versjonsskjema(utkast, koblinger, !kan);
    const grupper = gruppeliste([]);
    const kommentar = h("textarea", { rows: "2", name: "kommentar", "aria-label": "Kommentar til dataansvarlig" });
    const lagre = async (): Promise<void> => {
      await k.api.kall("PUT", `/admin/versjoner/${String(utkast.id)}`, skjema.verdi());
    };
    deler.push(
      h("section", { class: "kort", "data-testid": "utkast" },
        h("h2", {}, `Utkast – versjon ${String(utkast.versjon)}`),
        skjema.el,
        kan
          ? h("div", { class: "knapper" },
              h("button", { class: "primar", type: "button", onclick: () => void forsok(k, async () => { await lagre(); k.melding("Utkastet er lagret."); await last(); }) }, "Lagre utkast"),
              h("button", { type: "button", class: "fare", onclick: () => void forsok(k, async () => { await k.api.kall("DELETE", `/admin/versjoner/${String(utkast.id)}`); k.melding("Utkastet er slettet."); k.naviger("sporringer"); }) }, "Slett utkast"),
            )
          : null,
      ),
      testpanel(k, utkast),
    );
    if (kan) {
      deler.push(
        h("section", { class: "kort", "data-testid": "send" },
          h("h2", {}, "Send til godkjenning"),
          h("p", { class: "dempet" }, "Utkastet lagres og sendes. En annen enn deg må godkjenne det (fireøyneprinsippet)."),
          h("div", { class: "felt" }, h("span", {}, "Foreslåtte grupper"), grupper.el),
          felt("Kommentar", kommentar),
          h("div", { class: "knapper" },
            h("button", {
              class: "primar",
              type: "button",
              onclick: () =>
                void forsok(k, async () => {
                  await lagre();
                  await k.api.post(`/admin/versjoner/${String(utkast.id)}/send`, { kommentar: kommentar.value.trim() || null, foreslatte_grupper: grupper.verdi() });
                  k.melding("Sendt til godkjenning.");
                  await last();
                }),
            }, "Send til godkjenning"),
          ),
        ),
      );
    }
  }

  // Til godkjenning: dataansvarlig ser SQL, testresultat og foreslåtte grupper side om side.
  if (venter) {
    const sending = sisteSending(s, venter.id);
    const begrunnelse = h("textarea", { rows: "2", name: "begrunnelse", "aria-label": "Begrunnelse" });
    const giTilgang = h("input", { type: "checkbox", checked: true, name: "gi-tilgang" });
    const egen = venter.opprettet_av === k.meg.bruker_id;
    deler.push(
      h("section", { class: "kort", "data-testid": "godkjenning" },
        h("h2", {}, `Versjon ${String(venter.versjon)} venter på godkjenning`),
        h("div", { class: "tre" },
          h("div", {},
            h("h3", {}, "SQL"),
            versjonsskjema(venter, koblinger, true).el,
            h("p", { class: "dempet" }, `Laget av ${venter.opprettet_av}, ${tid(venter.opprettet)}.`),
          ),
          testpanel(k, venter),
          h("div", {},
            h("h3", {}, "Foreslåtte grupper"),
            sending?.grupper.length
              ? h("ul", { "data-testid": "foreslatte" }, sending.grupper.map((g) => h("li", {}, navnOgId(g.visningsnavn, g.ad_gruppe))))
              : h("p", { class: "dempet" }, "Ingen foreslått."),
            sending?.kommentar ? h("blockquote", {}, sending.kommentar) : null,
            sending ? h("p", { class: "dempet" }, `Sendt av ${sending.bruker}.`) : null,
            k.har("dataansvarlig")
              ? h("div", {},
                  egen ? h("p", { class: "melding feil" }, "Du laget denne versjonen selv og kan ikke godkjenne den.") : null,
                  sending?.grupper.length ? h("label", { class: "valg" }, giTilgang, " Gi de foreslåtte gruppene tilgang") : null,
                  felt("Begrunnelse (kreves ved avvisning)", begrunnelse),
                  h("div", { class: "knapper" },
                    h("button", {
                      class: "primar",
                      type: "button",
                      onclick: () =>
                        void forsok(k, async () => {
                          await k.api.post(`/admin/versjoner/${String(venter.id)}/godkjenn`, { kommentar: begrunnelse.value.trim() || null });
                          if (giTilgang.checked) {
                            for (const g of sending?.grupper ?? []) {
                              await k.api.kall("PUT", `/admin/sporringer/${String(s.id)}/tilganger`, { ...g, krever_formaal: true, maks_rader: 1000 });
                            }
                          }
                          k.melding("Versjonen er godkjent og publisert.");
                          await last();
                        }),
                    }, "Godkjenn"),
                    h("button", { class: "fare", type: "button", onclick: handlingMedBegrunnelse(k, `/admin/versjoner/${String(venter.id)}/avvis`, begrunnelse, "Versjonen er avvist.", last) }, "Avvis"),
                  ),
                )
              : null,
            k.har("analytiker")
              ? h("div", { class: "knapper" }, h("button", { type: "button", onclick: handling(`/admin/versjoner/${String(venter.id)}/trekk-tilbake`, {}, "Trukket tilbake til utkast.") }, "Trekk tilbake"))
              : null,
          ),
        ),
      ),
    );
  }

  // Publisert: skrivebeskyttet, ny versjon, trekk.
  if (publisert) {
    const begrunnelse = h("textarea", { rows: "2", name: "trekk-begrunnelse", "aria-label": "Begrunnelse for å trekke" });
    deler.push(
      h("section", { class: "kort", "data-testid": "publisert" },
        h("h2", {}, `Publisert – versjon ${String(publisert.versjon)}`),
        h("p", { class: "dempet" }, `Godkjent av ${publisert.godkjent_av ?? ""}, ${tid(publisert.godkjent)}. Publiserte versjoner er låst; endringer gir en ny versjon.`),
        versjonsskjema(publisert, koblinger, true).el,
        h("div", { class: "knapper" },
          k.har("analytiker") && !utkast && !venter
            ? h("button", { type: "button", onclick: handling(`/admin/versjoner/${String(publisert.id)}/ny-versjon`, {}, "Ny versjon laget som utkast.") }, "Lag ny versjon")
            : null,
        ),
        k.har("dataansvarlig")
          ? h("details", {},
              h("summary", {}, "Trekk spørringen"),
              felt("Begrunnelse", begrunnelse),
              h("button", { class: "fare", type: "button", onclick: handlingMedBegrunnelse(k, `/admin/versjoner/${String(publisert.id)}/trekk`, begrunnelse, "Spørringen er trukket.", last) }, "Trekk"),
            )
          : null,
      ),
    );
  }

  if (!utkast && !venter && !publisert && k.har("analytiker")) {
    const siste = s.versjoner.at(-1);
    if (siste) {
      deler.push(h("section", { class: "kort" },
        h("p", {}, "Ingen versjon er åpen eller publisert."),
        h("button", { type: "button", onclick: handling(`/admin/versjoner/${String(siste.id)}/ny-versjon`, {}, "Ny versjon laget som utkast.") }, `Lag ny versjon fra v${String(siste.versjon)}`),
      ));
    }
  }

  deler.push(tilgangsdel(k, s, last));
  deler.push(historikk(s));

  erstatt(
    el,
    h("div", { class: "overskrift" }, h("h1", { "data-testid": "sporringsnavn" }, s.navn), h("a", { href: "#/sporringer" }, "Alle spørringer")),
    h("p", {}, s.beskrivelse, s.domene ? h("span", { class: "merke" }, s.domene) : null),
    deler,
  );
}

function handlingMedBegrunnelse(k: Kontekst, sti: string, felt_: HTMLTextAreaElement, ok: string, last: () => Promise<void>) {
  return (): void =>
    void forsok(k, async () => {
      const b = felt_.value.trim();
      if (!b) throw new Error("Skriv en begrunnelse.");
      await k.api.post(sti, { begrunnelse: b });
      k.melding(ok);
      await last();
    });
}

function tilgangsdel(k: Kontekst, s: Sporring, last: () => Promise<void>): HTMLElement {
  const kan = k.har("dataansvarlig");
  const gruppe = h("input", { name: "ad_gruppe", placeholder: "Gruppe-ID", "aria-label": "Gruppe-ID", required: true });
  const visningsnavn = h("input", { name: "visningsnavn", placeholder: "Visningsnavn", "aria-label": "Visningsnavn" });
  const formaal = h("input", { type: "checkbox", name: "krever_formaal", checked: true });
  const maks = h("input", { type: "number", name: "maks_rader", value: "1000", min: "1", "aria-label": "Maks rader" });
  const skjema = h("form", { class: "rad" }, gruppe, visningsnavn, h("label", { class: "valg" }, formaal, " Krever formål"), maks, h("button", { type: "submit" }, "Lagre tilgang"));
  skjema.addEventListener("submit", (e) => {
    e.preventDefault();
    void forsok(k, async () => {
      await k.api.kall("PUT", `/admin/sporringer/${String(s.id)}/tilganger`, {
        ad_gruppe: gruppe.value.trim(),
        visningsnavn: visningsnavn.value.trim(),
        krever_formaal: formaal.checked,
        maks_rader: Number(maks.value),
      });
      k.melding("Tilgangen er lagret.");
      await last();
    });
  });
  return h(
    "section",
    { class: "kort", "data-testid": "tilganger" },
    h("h2", {}, "Tilganger"),
    h("p", { class: "dempet" }, "Gruppene som kan kjøre den publiserte versjonen. Navnet lagres her; det slås ikke opp i katalogtjenesten."),
    s.tilganger.length
      ? h("table", { class: "tabell" },
          h("thead", {}, h("tr", {}, h("th", {}, "Gruppe"), h("th", {}, "Formål"), h("th", { class: "tall" }, "Maks rader"), h("th", {}, ""))),
          h("tbody", {}, s.tilganger.map((t) =>
            h("tr", {},
              h("td", {}, navnOgId(t.visningsnavn, t.ad_gruppe)),
              h("td", {}, t.krever_formaal ? "Kreves" : "Kreves ikke"),
              h("td", { class: "tall" }, t.maks_rader),
              h("td", {}, kan
                ? h("button", { type: "button", class: "lenke", onclick: () => void forsok(k, async () => {
                    await k.api.kall("DELETE", `/admin/sporringer/${String(s.id)}/tilganger/${encodeURIComponent(t.ad_gruppe)}`);
                    k.melding("Tilgangen er fjernet.");
                    await last();
                  }) }, "Fjern")
                : null),
            ),
          )),
        )
      : h("p", { class: "dempet" }, "Ingen grupper har tilgang."),
    kan ? skjema : null,
  );
}

function historikk(s: Sporring): HTMLElement {
  const versjon = new Map(s.versjoner.map((v) => [v.id, v.versjon]));
  return h(
    "section",
    { class: "kort" },
    h("h2", {}, "Historikk"),
    h("table", { class: "tabell kompakt" },
      h("thead", {}, h("tr", {}, ["Tid", "Versjon", "Hendelse", "Av", "Begrunnelse"].map((t) => h("th", {}, t)))),
      h("tbody", {}, s.hendelser.map((x) =>
        h("tr", {},
          h("td", {}, tid(x.tid)),
          h("td", {}, `v${String(versjon.get(x.versjon_id) ?? "?")}`),
          h("td", {}, HENDELSESNAVN[x.hendelse] ?? x.hendelse),
          h("td", {}, brukernavn(x.bruker, x.bruker_id)),
          h("td", {}, x.begrunnelse ?? ""),
        ),
      )),
    ),
    h("h3", {}, "Versjoner"),
    h("table", { class: "tabell kompakt" },
      h("thead", {}, h("tr", {}, ["Versjon", "Status", "Laget av", "Godkjent av"].map((t) => h("th", {}, t)))),
      h("tbody", {}, s.versjoner.map((v) =>
        h("tr", {}, h("td", {}, `v${String(v.versjon)}`), h("td", {}, STATUSNAVN[v.status] ?? v.status), h("td", {}, v.opprettet_av), h("td", {}, v.godkjent_av ?? "")),
      )),
    ),
  );
}
