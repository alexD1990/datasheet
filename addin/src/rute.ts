// Oppgaveruten: «Hent data», «Berik kolonne» og «Oppdater». Kjenner bare ExcelFlate, Palogging og
// ApiKlient, så den er lik i Excel og i nettleservarianten.
import { ApiKlient, type KatalogOppforing, type Kjoring } from "./api";
import { analyser, del, koble, type Analyse } from "./berik";
import { celleadresse } from "./bolker";
import type { Celleverdi, ExcelFlate, Markering, TabellInfo, TabellMetadata } from "./excel/flate";
import { arknavn, skrivOmrade, skrivTabell, tabellnavn } from "./excel/skriv";
import { forklar, type Forklaring } from "./feil";
import { NOKKELNAVN } from "./nokkeltyper";
import type { Oppsett } from "./oppsett";
import { IkkeInnlogget, type Palogging } from "./palogging/flate";
import { AvbruttInnlogging } from "./palogging/vindu";
import { hint, validerSkjema, type ParameterDef } from "./skjema";

export interface Avhengigheter {
  excel: ExcelFlate;
  palogging: Palogging;
  oppsett: Oppsett;
  /** Der formålet huskes i økten (sessionStorage). */
  lager: Pick<Storage, "getItem" | "setItem">;
  api?: ApiKlient;
  na?: () => Date;
}

type Fane = "hent" | "berik" | "oppdater";
const FORMAAL_NOKKEL = "datasheet.formaal";

const MAL = `
<header class="topp">
  <h1>Datasheet</h1>
  <div class="innlogging">
    <span id="bruker" data-testid="bruker"></span>
    <button type="button" id="logg-inn">Logg inn</button>
    <button type="button" id="logg-ut" class="lenke" hidden>Logg ut</button>
  </div>
</header>
<main id="innhold" hidden>
  <div role="tablist" aria-label="Hva vil du gjøre?" class="faner">
    <button type="button" role="tab" id="fane-hent" aria-controls="hent" aria-selected="true">Hent data</button>
    <button type="button" role="tab" id="fane-berik" aria-controls="berik" aria-selected="false">Berik kolonne</button>
    <button type="button" role="tab" id="fane-oppdater" aria-controls="oppdater" aria-selected="false">Oppdater</button>
  </div>
  <div class="felt">
    <label for="formaal">Formål eller saksnummer</label>
    <input id="formaal" autocomplete="off" maxlength="500" aria-describedby="formaal-hint formaal-feil">
    <small id="formaal-hint">Huskes til du lukker tillegget. Logges sammen med kjøringen.</small>
    <span class="feltfeil" id="formaal-feil" role="alert"></span>
  </div>
  <section id="hent" role="tabpanel" aria-labelledby="fane-hent">
    <div class="felt">
      <label for="sporring">Spørring</label>
      <select id="sporring"></select>
    </div>
    <p id="beskrivelse" class="beskrivelse"></p>
    <form id="skjema" novalidate></form>
    <button type="button" id="kjor" class="hoved">Hent data</button>
  </section>
  <section id="berik" role="tabpanel" aria-labelledby="fane-berik" hidden>
    <p>Marker cellene med fødselsnumre, organisasjonsnumre eller kontonumre (gjerne med overskriften), og trykk «Bruk markeringen».</p>
    <button type="button" id="les-markering">Bruk markeringen</button>
    <p id="markering-info" data-testid="markering-info"></p>
    <div class="felt" id="berikelse-felt" hidden>
      <label for="berikelse">Berikelse</label>
      <select id="berikelse"></select>
      <p id="berikelse-beskrivelse" class="beskrivelse"></p>
    </div>
    <button type="button" id="berik-knapp" class="hoved" hidden>Berik kolonne</button>
  </section>
  <section id="oppdater" role="tabpanel" aria-labelledby="fane-oppdater" hidden>
    <p>Marker en celle i en tabell du har hentet med «Hent data», og trykk «Oppdater tabellen». Den kjøres på nytt med de samme parameterne.</p>
    <p id="tabell-info" data-testid="tabell-info"></p>
    <button type="button" id="oppdater-knapp" class="hoved">Oppdater tabellen</button>
  </section>
</main>
<div id="bekreft" class="bekreft" role="alertdialog" aria-modal="true" aria-labelledby="bekreft-tekst" hidden>
  <p id="bekreft-tekst"></p>
  <div class="knapper">
    <button type="button" id="bekreft-ja" class="hoved"></button>
    <button type="button" id="bekreft-nei">Avbryt</button>
  </div>
</div>
<div id="melding" class="melding" data-testid="melding" role="status" aria-live="polite" hidden></div>
`;

export class Oppgaverute {
  private readonly api: ApiKlient;
  private readonly na: () => Date;
  private katalog: KatalogOppforing[] = [];
  private berikelser: KatalogOppforing[] = [];
  private markering: { markering: Markering; analyse: Analyse } | null = null;
  private opptatt = false;

  constructor(
    private readonly rot: HTMLElement,
    private readonly a: Avhengigheter,
  ) {
    this.api = a.api ?? new ApiKlient(a.oppsett.api, a.palogging);
    this.na = a.na ?? (() => new Date());
  }

  // eslint-disable-next-line @typescript-eslint/no-unnecessary-type-parameters -- typen bestemmes av kalleren
  private el<T extends HTMLElement = HTMLElement>(id: string): T {
    const e = this.rot.querySelector<T>(`#${id}`);
    if (!e) throw new Error(`mangler #${id}`);
    return e;
  }

  async start(): Promise<void> {
    this.rot.innerHTML = MAL;
    const formaal = this.el<HTMLInputElement>("formaal");
    formaal.value = this.a.lager.getItem(FORMAAL_NOKKEL) ?? "";
    formaal.addEventListener("input", () => {
      this.a.lager.setItem(FORMAAL_NOKKEL, formaal.value);
      this.el("formaal-feil").textContent = "";
    });
    this.el("logg-inn").addEventListener("click", () => void this.loggInn());
    this.el("logg-ut").addEventListener("click", () => void this.loggUt());
    for (const f of ["hent", "berik", "oppdater"] as const) this.el(`fane-${f}`).addEventListener("click", () => void this.visFane(f));
    this.el<HTMLSelectElement>("sporring").addEventListener("change", () => {
      this.visSkjema();
    });
    this.el<HTMLSelectElement>("berikelse").addEventListener("change", () => {
      this.visBerikelse();
    });
    this.el("kjor").addEventListener("click", () => void this.jobb(() => this.hentData()));
    this.el("les-markering").addEventListener("click", () => void this.jobb(() => this.lesMarkering()));
    this.el("berik-knapp").addEventListener("click", () => void this.jobb(() => this.berik()));
    this.el("oppdater-knapp").addEventListener("click", () => void this.jobb(() => this.oppdater()));
    // Entra: single sign-on uten vindu hvis Office har en innlogget bruker.
    try {
      await this.a.palogging.hentToken(false);
      await this.innlogget();
    } catch {
      this.visInnlogging();
    }
  }

  /** Fra høyreklikkmenyen: vis «Berik kolonne» og les markeringen med en gang. */
  async berikFraMeny(): Promise<void> {
    if (!this.a.palogging.bruker()) {
      this.vis("advarsel", { tittel: "Logg inn først", tekst: "Du må være logget inn for å berike en kolonne.", rad: "Trykk «Logg inn».", kjoringId: null });
      return;
    }
    await this.visFane("berik");
    await this.jobb(() => this.lesMarkering());
  }

  // --- innlogging ---

  private visInnlogging(): void {
    this.el("bruker").textContent = "";
    this.el("logg-inn").hidden = false;
    this.el("logg-ut").hidden = true;
    this.el("innhold").hidden = true;
  }

  private async loggInn(): Promise<void> {
    try {
      await this.a.palogging.hentToken(true);
      await this.innlogget();
    } catch (e) {
      if (e instanceof AvbruttInnlogging) this.vis("advarsel", { tittel: "Ikke logget inn", tekst: e.message, rad: "Trykk «Logg inn» for å prøve igjen.", kjoringId: null });
      else this.visFeil(e);
    }
  }

  private async loggUt(): Promise<void> {
    await this.a.palogging.loggUt();
    this.katalog = [];
    this.visInnlogging();
    this.skjulMelding();
  }

  private async innlogget(): Promise<void> {
    this.el("bruker").textContent = `Innlogget som ${this.a.palogging.bruker() ?? "ukjent"}`;
    this.el("logg-inn").hidden = true;
    this.el("logg-ut").hidden = this.a.palogging.type === "entra";
    this.el("innhold").hidden = false;
    this.skjulMelding();
    await this.jobb(() => this.lastKatalog());
  }

  // --- felles ---

  private async visFane(fane: Fane): Promise<void> {
    for (const f of ["hent", "berik", "oppdater"] as const) {
      this.el(f).hidden = f !== fane;
      this.el(`fane-${f}`).setAttribute("aria-selected", String(f === fane));
    }
    if (fane === "oppdater") await this.jobb(() => this.visTabell());
  }

  private formaal(): string | null {
    return this.el<HTMLInputElement>("formaal").value.trim() || null;
  }

  private kreverFormaal(): boolean {
    const f = this.el("formaal-feil");
    f.textContent = "Formål eller saksnummer må fylles ut for denne spørringen.";
    this.el<HTMLInputElement>("formaal").focus();
    this.vis("feil", { tittel: "Formål mangler", tekst: "Denne spørringen krever formål eller saksnummer.", rad: "Fyll inn feltet «Formål eller saksnummer» og prøv igjen.", kjoringId: null });
    return false;
  }

  private async jobb(arbeid: () => Promise<void>): Promise<void> {
    if (this.opptatt) return;
    this.opptatt = true;
    this.rot.setAttribute("aria-busy", "true");
    for (const k of this.rot.querySelectorAll<HTMLButtonElement>("main button")) k.disabled = true;
    try {
      await arbeid();
    } catch (e) {
      this.visFeil(e);
    } finally {
      this.opptatt = false;
      this.rot.removeAttribute("aria-busy");
      for (const k of this.rot.querySelectorAll<HTMLButtonElement>("main button")) k.disabled = false;
    }
  }

  private visFeil(e: unknown): void {
    const f = forklar(e);
    if (e instanceof IkkeInnlogget || (f.tittel === "Innloggingen har gått ut")) this.visInnlogging();
    this.vis("feil", f);
  }

  private vis(type: "ok" | "advarsel" | "feil", f: Forklaring): void {
    const m = this.el("melding");
    m.hidden = false;
    m.className = `melding ${type}`;
    m.setAttribute("role", type === "feil" ? "alert" : "status");
    m.replaceChildren();
    const t = document.createElement("strong");
    t.textContent = f.tittel;
    const p = document.createElement("p");
    p.textContent = f.tekst;
    m.append(t, p);
    if (f.rad) {
      const r = document.createElement("p");
      r.textContent = f.rad;
      m.append(r);
    }
    if (f.kjoringId) {
      const k = document.createElement("p");
      k.className = "kjoring-id";
      k.textContent = `Kjørings-ID: ${f.kjoringId}`;
      k.dataset.testid = "kjoring-id";
      m.append(k);
    }
  }

  private skjulMelding(): void {
    this.el("melding").hidden = true;
  }

  /** Spør brukeren i ruten (confirm() virker ikke i Office). */
  private bekreft(tekst: string, ja: string, nei = "Avbryt"): Promise<boolean> {
    const boks = this.el("bekreft");
    this.el("bekreft-tekst").textContent = tekst;
    const jaKnapp = this.el<HTMLButtonElement>("bekreft-ja");
    const neiKnapp = this.el<HTMLButtonElement>("bekreft-nei");
    jaKnapp.textContent = ja;
    neiKnapp.textContent = nei;
    jaKnapp.disabled = false;
    neiKnapp.disabled = false;
    boks.hidden = false;
    jaKnapp.focus();
    return new Promise((ok) => {
      const svar = (v: boolean): void => {
        boks.hidden = true;
        jaKnapp.onclick = null;
        neiKnapp.onclick = null;
        ok(v);
      };
      jaKnapp.onclick = () => {
        svar(true);
      };
      neiKnapp.onclick = () => {
        svar(false);
      };
    });
  }

  // --- Hent data ---

  private async lastKatalog(): Promise<void> {
    this.katalog = await this.api.katalog();
    const velg = this.el<HTMLSelectElement>("sporring");
    velg.replaceChildren();
    const sporringer = this.katalog.filter((o) => o.inn_nokkeltype === null);
    for (const o of sporringer) velg.append(new Option(o.navn, String(o.id)));
    if (this.katalog.length === 0) {
      this.vis("advarsel", {
        tittel: "Ingen spørringer",
        tekst: "Du har ikke tilgang til noen spørringer i Datasheet.",
        rad: "Be lederen din eller dataansvarlig om tilgang hvis du trenger det i arbeidet.",
        kjoringId: null,
      });
    }
    this.el("kjor").hidden = sporringer.length === 0;
    this.visSkjema();
  }

  private valgtSporring(): KatalogOppforing | undefined {
    const id = Number(this.el<HTMLSelectElement>("sporring").value);
    return this.katalog.find((o) => o.id === id);
  }

  private visSkjema(): void {
    const o = this.valgtSporring();
    const skjema = this.el<HTMLFormElement>("skjema");
    skjema.replaceChildren();
    this.el("beskrivelse").textContent = o
      ? [o.beskrivelse, o.krever_formaal ? "Krever formål." : "", `Høyst ${o.maks_rader} rader.`].filter(Boolean).join(" ")
      : "";
    for (const p of o?.parametere ?? []) skjema.append(this.lagFelt(p));
  }

  private lagFelt(p: ParameterDef): HTMLElement {
    const boks = document.createElement("div");
    boks.className = "felt";
    const id = `p-${p.navn}`;
    const etikett = document.createElement("label");
    etikett.htmlFor = id;
    etikett.textContent = `${p.beskrivelse || p.navn}${p.pakrevd ? " *" : ""}`;
    const inn: HTMLInputElement | HTMLTextAreaElement = p.er_liste ? document.createElement("textarea") : document.createElement("input");
    inn.id = id;
    inn.name = p.navn;
    inn.dataset.type = p.type;
    inn.placeholder = p.er_liste ? "Én verdi per linje" : hint(p.type);
    if (p.type === "tall" || p.type === "fnr" || p.type === "orgnr" || p.type === "kontonr") inn.inputMode = "numeric";
    inn.setAttribute("aria-describedby", `feil-${p.navn}`);
    if (p.pakrevd) inn.required = true;
    const feil = document.createElement("span");
    feil.className = "feltfeil";
    feil.id = `feil-${p.navn}`;
    feil.setAttribute("role", "alert");
    inn.addEventListener("input", () => {
      feil.textContent = "";
      inn.removeAttribute("aria-invalid");
    });
    boks.append(etikett, inn, feil);
    return boks;
  }

  private async hentData(): Promise<void> {
    const o = this.valgtSporring();
    if (!o) return;
    const felt: Record<string, string> = {};
    for (const inn of this.el<HTMLFormElement>("skjema").querySelectorAll<HTMLInputElement | HTMLTextAreaElement>("input, textarea")) felt[inn.name] = inn.value;
    const v = validerSkjema(o.parametere, felt);
    if (!v.ok) {
      let forste: HTMLElement | null = null;
      for (const [navn, feil] of Object.entries(v.feil)) {
        this.el(`feil-${navn}`).textContent = feil;
        const inn = this.el(`p-${navn}`);
        inn.setAttribute("aria-invalid", "true");
        forste ??= inn;
      }
      forste?.focus();
      this.vis("feil", { tittel: "Sjekk feltene", tekst: "Noen felt er ikke fylt ut riktig.", rad: "Rett feltene som er merket, og prøv igjen.", kjoringId: null });
      return;
    }
    const formaal = this.formaal();
    if (o.krever_formaal && !formaal) {
      this.kreverFormaal();
      return;
    }
    this.vis("ok", { tittel: "Henter data …", tekst: o.navn, rad: "", kjoringId: null });
    const svar = await this.api.kjor(o.id, v.parametre, formaal);
    const ark = await this.a.excel.nyttArk(arknavn(o.navn));
    const tabell = await skrivTabell(this.a.excel, ark, 0, 0, svar.kolonner, svar.rader, await tabellnavn(this.a.excel, o.navn));
    await this.a.excel.lagreMetadata(tabell.id, this.metadata(o, v.parametre, formaal, svar));
    await this.a.excel.aktiverArk(ark);
    this.visResultat(svar, `Hentet ${svar.antall_rader} rader til arket «${ark}».`);
  }

  private metadata(o: KatalogOppforing, parametre: Record<string, unknown>, formaal: string | null, svar: Kjoring): TabellMetadata {
    return { versjon: 1, sporringId: o.id, sporringNavn: o.navn, parametre, formaal, kjoringId: svar.kjoring_id, tid: this.na().toISOString() };
  }

  private visResultat(svar: Kjoring, tekst: string): void {
    if (svar.avkortet) {
      this.vis("advarsel", {
        tittel: "Svaret er avkortet",
        tekst: `${tekst} Det finnes flere rader, men du fikk bare de første ${svar.antall_rader}, som er grensen for tilgangen din.`,
        rad: "Snevr inn søket (for eksempel en kortere periode) for å få med alt.",
        kjoringId: svar.kjoring_id,
      });
    } else {
      this.vis("ok", { tittel: "Ferdig", tekst, rad: "", kjoringId: svar.kjoring_id });
    }
  }

  // --- Berik kolonne ---

  private async lesMarkering(): Promise<void> {
    this.markering = null;
    this.el("berikelse-felt").hidden = true;
    this.el("berik-knapp").hidden = true;
    const m = await this.a.excel.lesMarkering();
    const kolonne = m.verdier.map((r) => r[0] ?? null);
    const analyse = analyser(kolonne);
    const adresse = `${celleadresse(m.rad, m.kolonne)}:${celleadresse(m.rad + m.rader - 1, m.kolonne)}`;
    const info = this.el("markering-info");
    if (analyse.type === null) {
      info.textContent = `Fant ingen fødselsnumre, organisasjonsnumre eller kontonumre i ${adresse}.`;
      this.vis("advarsel", { tittel: "Ingen nøkler", tekst: info.textContent, rad: "Marker cellene med nøklene og prøv igjen.", kjoringId: null });
      return;
    }
    const deler = [
      `Fant ${analyse.verdier.length - analyse.antallUgyldige} ${NOKKELNAVN[analyse.type]} i ${adresse}`,
      analyse.overskrift ? "første rad er overskrift" : "",
      analyse.antallTomme ? `${analyse.antallTomme} tomme celler hoppes over` : "",
      analyse.antallUgyldige ? `${analyse.antallUgyldige} ser ugyldige ut` : "",
      m.kolonner > 1 ? "bare første kolonne brukes" : "",
    ].filter(Boolean);
    info.textContent = `${deler.join(", ")}.`;
    this.berikelser = await this.api.katalog(analyse.type);
    const velg = this.el<HTMLSelectElement>("berikelse");
    velg.replaceChildren();
    for (const o of this.berikelser) velg.append(new Option(o.navn, String(o.id)));
    if (this.berikelser.length === 0) {
      this.vis("advarsel", { tittel: "Ingen berikelser", tekst: `Du har ingen berikelser for ${NOKKELNAVN[analyse.type]}.`, rad: "Be dataansvarlig om tilgang hvis du trenger det.", kjoringId: null });
      return;
    }
    this.markering = { markering: { ...m, kolonner: 1, verdier: kolonne.map((v) => [v]) }, analyse };
    this.el("berikelse-felt").hidden = false;
    this.el("berik-knapp").hidden = false;
    this.visBerikelse();
    this.skjulMelding();
  }

  private visBerikelse(): void {
    const o = this.valgtBerikelse();
    this.el("berikelse-beskrivelse").textContent = o ? [o.beskrivelse, o.krever_formaal ? "Krever formål." : ""].filter(Boolean).join(" ") : "";
  }

  private valgtBerikelse(): KatalogOppforing | undefined {
    const id = Number(this.el<HTMLSelectElement>("berikelse").value);
    return this.berikelser.find((o) => o.id === id);
  }

  private async berik(): Promise<void> {
    const valgt = this.markering;
    const o = this.valgtBerikelse();
    if (!valgt || !o) return;
    const formaal = this.formaal();
    if (o.krever_formaal && !formaal) {
      this.kreverFormaal();
      return;
    }
    const { markering: m, analyse } = valgt;
    const celler = m.verdier.map((r) => r[0] ?? null);
    this.vis("ok", { tittel: "Beriker …", tekst: `${analyse.verdier.length} nøkler`, rad: "", kjoringId: null });
    const svar: Kjoring[] = [];
    for (const bolk of del(analyse.verdier, this.a.oppsett.maksNoklerPerKall)) svar.push(await this.api.berik(o.id, bolk, formaal));
    const utfall = koble(celler, analyse, svar);
    const ider = svar.map((s) => s.kjoring_id);

    // Hvor de nye kolonnene skal stå: rett til høyre for markeringen. Uten overskrift i markeringen
    // skrives overskriftene i raden over, hvis den finnes og er tom.
    const kol = m.kolonne + m.kolonner;
    const bredde = utfall.kolonner.length;
    let start = m.rad;
    let rader: Celleverdi[][] = utfall.rader;
    if (!analyse.overskrift && m.rad > 0) {
      const over = await this.a.excel.lesOmrade({ ark: m.ark, rad: m.rad - 1, kolonne: kol, rader: 1, kolonner: bredde });
      if (over.flat().every((v) => v === null)) {
        start = m.rad - 1;
        rader = [utfall.kolonner, ...utfall.rader];
      }
    }
    const eksisterende = await this.a.excel.lesOmrade({ ark: m.ark, rad: start, kolonne: kol, rader: rader.length, kolonner: bredde });
    if (eksisterende.flat().some((v) => v !== null)) {
      const ja = await this.bekreft(
        `Det står allerede data i kolonnene til høyre for markeringen. Vil du sette inn ${bredde} nye kolonner? Ingenting blir overskrevet; det som står der nå, flyttes til høyre.`,
        `Sett inn ${bredde} kolonner`,
      );
      if (!ja) {
        this.vis("advarsel", { tittel: "Avbrutt", tekst: "Ingenting er endret i arket.", rad: "", kjoringId: ider[0] ?? null });
        return;
      }
      await this.a.excel.settInnKolonner(m.ark, kol, bredde);
    }
    await skrivOmrade(this.a.excel, m.ark, start, kol, rader);
    if (utfall.ugyldige.length) {
      await this.a.excel.merk(m.ark, utfall.ugyldige.map((i) => ({ rad: m.rad + i, kolonne: kol + bredde - 1 })));
    }
    const tekst = [
      `${String(utfall.antallTreff)} med treff`,
      utfall.antallUtenTreff ? `${utfall.antallUtenTreff} uten treff` : "",
      utfall.antallFlereTreff ? `${String(utfall.antallFlereTreff)} med flere treff (ikke fylt ut – bruk Hent data)` : "",
      utfall.ugyldige.length ? `${utfall.ugyldige.length} ugyldige (merket i kolonnen ${utfall.kolonner.at(-1) ?? ""})` : "",
    ].filter(Boolean);
    this.vis(utfall.ugyldige.length ? "advarsel" : "ok", {
      tittel: "Kolonnen er beriket",
      tekst: `${tekst.join(", ")}.`,
      rad: svar.some((s) => s.avkortet) ? "Svaret ble avkortet ved radgrensen; noen nøkler kan mangle treff." : "",
      kjoringId: ider.join(", "),
    });
  }

  // --- Oppdater ---

  private async finnHentetTabell(): Promise<{ tabell: TabellInfo; meta: TabellMetadata } | null> {
    const tabell = await this.a.excel.aktivTabell();
    const info = this.el("tabell-info");
    if (!tabell) {
      info.textContent = "Ingen tabell er markert. Marker en celle i en tabell du har hentet med Datasheet.";
      return null;
    }
    const meta = await this.a.excel.lesMetadata(tabell.id);
    if (!meta) {
      info.textContent = "Tabellen er ikke hentet med Datasheet, og kan ikke oppdateres her.";
      return null;
    }
    const tid = new Date(meta.tid).toLocaleString("nb-NO", { dateStyle: "short", timeStyle: "short" });
    info.textContent = `«${meta.sporringNavn}», hentet ${tid}${meta.formaal ? ` med formål «${meta.formaal}»` : ""}.`;
    return { tabell, meta };
  }

  private async visTabell(): Promise<void> {
    await this.finnHentetTabell();
  }

  private async oppdater(): Promise<void> {
    const funnet = await this.finnHentetTabell();
    if (!funnet) {
      this.vis("advarsel", { tittel: "Ingen tabell å oppdatere", tekst: this.el("tabell-info").textContent, rad: "", kjoringId: null });
      return;
    }
    const { tabell, meta } = funnet;
    const o = await this.api.katalogOppforing(meta.sporringId);
    let formaal = this.formaal();
    if (meta.formaal && (formaal === null || formaal === meta.formaal)) {
      const ja = await this.bekreft(`Bruke samme formål som sist: «${meta.formaal}»?`, "Bruk samme formål");
      if (!ja) {
        this.el<HTMLInputElement>("formaal").focus();
        this.vis("advarsel", { tittel: "Skriv et nytt formål", tekst: "Fyll inn feltet «Formål eller saksnummer» og trykk «Oppdater tabellen» igjen.", rad: "", kjoringId: null });
        if (formaal === meta.formaal) this.el<HTMLInputElement>("formaal").value = "";
        return;
      }
      formaal = meta.formaal;
    }
    if (o.krever_formaal && !formaal) {
      this.kreverFormaal();
      return;
    }
    const svar = await this.api.kjor(o.id, meta.parametre, formaal);
    const gammel = tabell.omrade;
    // Blir tabellen større, må cellene under og til høyre være tomme; ingenting overskrives.
    const nyeRader = svar.rader.length + 1;
    const nyeKolonner = svar.kolonner.length;
    const sjekk = [
      nyeRader > gammel.rader ? { ark: gammel.ark, rad: gammel.rad + gammel.rader, kolonne: gammel.kolonne, rader: nyeRader - gammel.rader, kolonner: Math.max(nyeKolonner, gammel.kolonner) } : null,
      nyeKolonner > gammel.kolonner ? { ark: gammel.ark, rad: gammel.rad, kolonne: gammel.kolonne + gammel.kolonner, rader: Math.min(nyeRader, gammel.rader), kolonner: nyeKolonner - gammel.kolonner } : null,
    ];
    let plass = true;
    for (const omr of sjekk) {
      if (omr && (await this.a.excel.lesOmrade(omr)).flat().some((v) => v !== null)) plass = false;
    }
    if (!plass) {
      // Kjøringen er gjort og logget. Brukeren skal få dataene med mindre hun selv velger det bort:
      // svaret legges på et nytt ark, det gamle står urørt, og metadataene følger den nye tabellen.
      const nyttArk = await this.bekreft(
        "Det nye svaret er større enn tabellen, og det står data under eller til høyre for den. Vil du legge det nye svaret på et nytt ark? Det gamle arket blir stående urørt.",
        "Legg på nytt ark",
        "Forkast svaret",
      );
      if (!nyttArk) {
        this.vis("advarsel", {
          tittel: "Svaret er forkastet",
          tekst: "Tabellen er ikke endret. Kjøringen er likevel logget.",
          rad: "",
          kjoringId: svar.kjoring_id,
        });
        return;
      }
      const ark = await this.a.excel.nyttArk(arknavn(o.navn));
      const ny = await skrivTabell(this.a.excel, ark, 0, 0, svar.kolonner, svar.rader, await tabellnavn(this.a.excel, o.navn));
      await this.a.excel.slettMetadata(tabell.id);
      await this.a.excel.lagreMetadata(ny.id, this.metadata(o, meta.parametre, formaal, svar));
      await this.a.excel.aktiverArk(ark);
      await this.finnHentetTabell();
      this.visResultat(svar, `Det nye svaret med ${String(svar.antall_rader)} rader ligger på arket «${ark}». Den gamle tabellen er ikke endret.`);
      return;
    }
    await this.a.excel.fjernTabell(tabell.id);
    await this.a.excel.slettMetadata(tabell.id);
    const ny = await skrivTabell(this.a.excel, gammel.ark, gammel.rad, gammel.kolonne, svar.kolonner, svar.rader, tabell.navn);
    await this.a.excel.lagreMetadata(ny.id, this.metadata(o, meta.parametre, formaal, svar));
    await this.finnHentetTabell();
    this.visResultat(svar, `Tabellen er oppdatert med ${svar.antall_rader} rader.`);
  }
}
