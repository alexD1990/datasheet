// Oppgaveruten: «Hent data», «Berik kolonne» og «Oppdater». Kjenner bare ExcelFlate, Palogging og
// ApiKlient, så den er lik i Excel og i nettleservarianten.
import { ApiKlient, type KatalogOppforing, type Kjoring } from "./api";
import { NOKKELOVERSKRIFT, analyser, del, koble, type Analyse } from "./berik";
import { celleadresse } from "./bolker";
import type { ExcelFlate, Markering, Merknad, TabellInfo, TabellMetadata } from "./excel/flate";
import { arknavn, forbered, skrivNokkelOverskrift, skrivOmrade, skrivTabell, tabellnavn } from "./excel/skriv";
import { forklar, type Forklaring } from "./feil";
import { MarkeringsVakt, Minne, SisteValg } from "./markering";
import { NOKKELNAVN, NOKKELNAVN_ENTALL } from "./nokkeltyper";
import type { Oppsett } from "./oppsett";
import { IkkeInnlogget, type Palogging } from "./palogging/flate";
import { AvbruttInnlogging } from "./palogging/vindu";
import { hint, validerSkjema, type ParameterDef } from "./skjema";
import { antall, visVerdi } from "./tekst";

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
const FANER = ["hent", "berik", "oppdater"] as const;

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
  <section id="hentet-info" class="hentet-info" data-testid="hentet-info" aria-label="Om tabellen du har markert" hidden></section>
  <section id="hent" role="tabpanel" aria-labelledby="fane-hent">
    <div class="felt">
      <label for="sporring">Spørring</label>
      <select id="sporring"></select>
    </div>
    <p id="beskrivelse" class="beskrivelse"></p>
    <form id="skjema" novalidate></form>
    <div class="handling" id="handling-hent">
      <div class="felt" id="formaal-felt">
        <label for="formaal">Formål eller saksnummer</label>
        <input id="formaal" autocomplete="off" maxlength="500" aria-describedby="formaal-hint formaal-feil">
        <small id="formaal-hint">Huskes til du lukker tillegget. Logges sammen med kjøringen.</small>
        <span class="feltfeil" id="formaal-feil" role="alert"></span>
      </div>
      <button type="button" id="kjor" class="hoved">Hent data</button>
    </div>
  </section>
  <section id="berik" role="tabpanel" aria-labelledby="fane-berik" hidden>
    <p>Marker cellene med fødselsnumre, organisasjonsnumre eller kontonumre (gjerne med overskriften). Datasheet leser markeringen selv.</p>
    <p id="markering-info" data-testid="markering-info"></p>
    <p id="markering-advarsel" class="advarsel-tekst" data-testid="markering-advarsel" hidden></p>
    <div class="felt" id="berikelse-felt" hidden>
      <label for="berikelse">Berikelse</label>
      <select id="berikelse"></select>
      <p id="berikelse-beskrivelse" class="beskrivelse"></p>
    </div>
    <div class="handling" id="handling-berik">
      <button type="button" id="berik-knapp" class="hoved" hidden>Berik kolonne</button>
    </div>
  </section>
  <section id="oppdater" role="tabpanel" aria-labelledby="fane-oppdater" hidden>
    <p>Marker en celle i en tabell du har hentet med «Hent data», og trykk «Oppdater tabellen». Den kjøres på nytt med de samme parameterne.</p>
    <p id="tabell-info" data-testid="tabell-info"></p>
    <div class="handling" id="handling-oppdater">
      <button type="button" id="oppdater-knapp" class="hoved">Oppdater tabellen</button>
    </div>
  </section>
</main>
<div id="bekreft" class="bekreft" role="alertdialog" aria-modal="true" aria-labelledby="bekreft-tekst" hidden>
  <p id="bekreft-tekst"></p>
  <div class="felt" id="bekreft-felt-boks" hidden>
    <label for="bekreft-felt" id="bekreft-felt-etikett"></label>
    <input id="bekreft-felt" autocomplete="off" maxlength="100">
  </div>
  <div class="knapper">
    <button type="button" id="bekreft-ja" class="hoved"></button>
    <button type="button" id="bekreft-nei">Avbryt</button>
  </div>
</div>
<div id="melding" class="melding" data-testid="melding" role="status" aria-live="polite" hidden></div>
`;

/** «123 rader» med riktig entall og flertall. */
const raderTekst = (n: number): string => antall(n, "rad", "rader");

export class Oppgaverute {
  private readonly api: ApiKlient;
  private readonly na: () => Date;
  private katalog: KatalogOppforing[] = [];
  private berikelser: KatalogOppforing[] = [];
  private markering: { markering: Markering; analyse: Analyse; tabellnavn: string | null } | null = null;
  private opptatt = false;
  private fane: Fane = "hent";
  /** Krever spørringen til tabellen i «Oppdater» formål? Null når det ikke er kjent. */
  private oppdaterKreverFormaal: boolean | null = null;
  private infoTidtaker: ReturnType<typeof setTimeout> | undefined;
  private infoLop = 0;
  /** Hvor markeringen sto sist ruten så den. Brukes til å skjule gamle meldinger og lese markeringen på nytt. */
  private readonly vakt: MarkeringsVakt;
  /** Berikelsene per nøkkeltype, hentet én gang i økten. */
  private readonly berikelsesminne = new Minne<KatalogOppforing[]>();
  /** Siste valgte berikelse per nøkkeltype i økten (V118). */
  private readonly sisteBerikelse = new SisteValg();

  constructor(
    private readonly rot: HTMLElement,
    private readonly a: Avhengigheter,
  ) {
    this.api = a.api ?? new ApiKlient(a.oppsett.api, a.palogging);
    this.na = a.na ?? (() => new Date());
    this.vakt = new MarkeringsVakt(() => a.excel.markeringsadresse());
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
    for (const f of FANER) this.el(`fane-${f}`).addEventListener("click", () => void this.visFane(f));
    this.el<HTMLSelectElement>("sporring").addEventListener("change", () => {
      this.visSkjema();
    });
    this.el<HTMLSelectElement>("berikelse").addEventListener("change", () => {
      this.husk();
      this.visBerikelse();
    });
    this.el("kjor").addEventListener("click", () => void this.jobb(() => this.hentData()));
    this.el("berik-knapp").addEventListener("click", () => void this.jobb(() => this.berik()));
    this.el("oppdater-knapp").addEventListener("click", () => void this.jobb(() => this.oppdater()));
    this.oppdaterFormaalFelt();
    // Når markeringen flytter seg: vis hva som står om tabellen (spørring, parametere, tid).
    try {
      await this.a.excel.vedMarkeringEndret(() => {
        this.planleggInfo();
      });
    } catch {
      // Uten lytter vises opplysningene ved «Hent data» og «Oppdater», men ikke når markeringen flytter seg.
    }
    // Entra: single sign-on uten vindu hvis Office har en innlogget bruker.
    try {
      await this.a.palogging.hentToken(false);
      await this.innlogget();
    } catch {
      this.visInnlogging();
    }
  }

  /**
   * Fra høyreklikkmenyen. Oppgaveruten åpnes alltid først, så meldinger og spørsmål har et sted å stå.
   * Er det én berikelse for nøkkeltypen og formål ikke trengs eller er fylt ut, kjøres den med en
   * gang. Ellers står fanen «Berik kolonne» klar med markeringen valgt, og ruten sier hva som mangler.
   */
  async berikFraMeny(apneRute: () => Promise<void> = () => Promise.resolve(), startet: () => void = () => undefined): Promise<void> {
    try {
      await apneRute();
    } catch {
      // Ruten kan allerede være åpen; meldingene under står i ruten uansett.
    }
    if (this.opptatt) {
      this.vis("advarsel", { tittel: "Tillegget er opptatt", tekst: "Det pågår noe annet i Datasheet akkurat nå.", rad: "Vent til det er ferdig, og velg «Berik kolonne» på nytt.", kjoringId: null });
      return;
    }
    if (!this.a.palogging.bruker()) {
      this.visInnlogging();
      this.vis("advarsel", { tittel: "Logg inn først", tekst: "Du må være logget inn for å berike en kolonne.", rad: "Trykk «Logg inn».", kjoringId: null });
      return;
    }
    await this.visFane("berik", false);
    await this.jobb(async () => {
      this.vis("ok", { tittel: "Leser markeringen …", tekst: "", rad: "", kjoringId: null });
      if (!(await this.lesMarkering())) return;
      if (this.berikelser.length > 1 && !this.husketBerikelse()) {
        this.vis("advarsel", {
          tittel: "Velg berikelse",
          tekst: `Det finnes ${String(this.berikelser.length)} berikelser for denne nøkkeltypen.`,
          rad: "Velg en av dem i listen og trykk «Berik kolonne».",
          kjoringId: null,
        });
        return;
      }
      const o = this.valgtBerikelse();
      if (o?.krever_formaal && !this.formaal()) {
        this.kreverFormaal();
        return;
      }
      // Berikelsen fortsetter i den delte kjøretiden, også når den stopper for å spørre brukeren i ruten.
      startet();
      await this.berik();
    });
  }

  /** Viser en feil fra menyhandlingen i ruten (aldri i stillhet). */
  visMenyFeil(feil: unknown): void {
    this.visFeil(feil);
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
    this.berikelsesminne.tom();
    this.sisteBerikelse.tom();
    this.visInnlogging();
    this.skjulMelding();
  }

  private async innlogget(): Promise<void> {
    this.el("bruker").textContent = `Innlogget som ${this.a.palogging.bruker() ?? "ukjent"}`;
    this.el("logg-inn").hidden = true;
    this.el("logg-ut").hidden = this.a.palogging.type === "entra";
    this.el("innhold").hidden = false;
    this.skjulMelding();
    this.berikelsesminne.tom();
    this.sisteBerikelse.tom();
    await this.jobb(() => this.lastKatalog());
    this.planleggInfo(false);
  }

  // --- felles ---

  private async visFane(fane: Fane, les = true): Promise<void> {
    // En melding om noe som er gjort, hører ikke hjemme på en annen fane. Mens en jobb pågår, eller et
    // spørsmål venter på svar (det skjer alltid i en jobb), står den.
    if (!this.opptatt) this.skjulMelding();
    this.fane = fane;
    for (const f of FANER) {
      this.el(f).hidden = f !== fane;
      this.el(`fane-${f}`).setAttribute("aria-selected", String(f === fane));
    }
    // Formålsfeltet står rett over knappen i fanen, så det er synlig uten å rulle.
    this.el(`handling-${fane}`).prepend(this.el("formaal-felt"));
    if (fane === "oppdater") await this.jobb(() => this.visTabell());
    // «Berik kolonne» leser markeringen selv når fanen åpnes.
    else if (fane === "berik" && les) await this.jobb(() => this.lesMarkering(true).then(() => undefined));
    this.oppdaterFormaalFelt();
  }

  /** Formålsfeltet står over kjøreknappen i fanen. Teksten under sier om spørringen krever formål. */
  private oppdaterFormaalFelt(): void {
    let krever: boolean | null;
    let synlig: boolean;
    if (this.fane === "hent") {
      krever = this.valgtSporring()?.krever_formaal ?? false;
      synlig = this.valgtSporring() !== undefined;
    } else if (this.fane === "berik") {
      // Feltet står der så snart brukeren er innlogget. Om berikelsen krever formål, vet vi først når markeringen er lest.
      synlig = true;
      krever = this.el("berik-knapp").hidden ? null : (this.valgtBerikelse()?.krever_formaal ?? false);
    } else {
      synlig = true;
      krever = this.oppdaterKreverFormaal ?? false;
    }
    this.el("formaal-felt").hidden = !synlig;
    const krav = krever === null ? "Må fylles ut hvis berikelsen krever det." : krever ? "Må fylles ut for denne spørringen." : "Valgfritt for denne spørringen.";
    this.el("formaal-hint").textContent = `${krav} Huskes til du lukker tillegget. Logges sammen med kjøringen.`;
  }

  private formaal(): string | null {
    return this.el<HTMLInputElement>("formaal").value.trim() || null;
  }

  private kreverFormaal(): boolean {
    this.el("formaal-felt").hidden = false;
    const f = this.el("formaal-feil");
    f.textContent = "Formål eller saksnummer må fylles ut for denne spørringen.";
    this.el<HTMLInputElement>("formaal").focus();
    this.vis("feil", { tittel: "Formål mangler", tekst: "Denne spørringen krever formål eller saksnummer.", rad: "Fyll inn feltet «Formål eller saksnummer» og prøv igjen.", kjoringId: null });
    return false;
  }

  private async jobb(arbeid: () => Promise<void>): Promise<void> {
    if (this.opptatt) {
      this.vis("advarsel", { tittel: "Vent litt", tekst: "Datasheet er opptatt med noe annet.", rad: "Prøv igjen når det er ferdig.", kjoringId: null });
      return;
    }
    this.opptatt = true;
    this.rot.setAttribute("aria-busy", "true");
    for (const k of this.rot.querySelectorAll<HTMLButtonElement>("main button")) k.disabled = true;
    try {
      await arbeid();
    } catch (e) {
      this.visFeil(e);
    } finally {
      // Tilleggets egne skrivinger kan ha flyttet markeringen; det er ikke noe brukeren har gjort.
      await this.vakt.settBasis();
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
    m.append(t);
    if (f.tekst) {
      const p = document.createElement("p");
      p.textContent = f.tekst;
      m.append(p);
    }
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

  /** Spør brukeren i ruten (confirm() virker ikke i Office). Første knapp har fokus og er standardsvaret. */
  private async bekreft(tekst: string, ja: string, nei = "Avbryt"): Promise<boolean> {
    return (await this.sporr(tekst, ja, nei)).ja;
  }

  /** Som `bekreft`, men med et tekstfelt som er fylt ut på forhånd. Gir også teksten brukeren endte opp med. */
  private sporr(tekst: string, ja: string, nei = "Avbryt", felt?: { etikett: string; verdi: string }): Promise<{ ja: boolean; verdi: string }> {
    const boks = this.el("bekreft");
    this.el("bekreft-tekst").textContent = tekst;
    const jaKnapp = this.el<HTMLButtonElement>("bekreft-ja");
    const neiKnapp = this.el<HTMLButtonElement>("bekreft-nei");
    const inn = this.el<HTMLInputElement>("bekreft-felt");
    this.el("bekreft-felt-boks").hidden = felt === undefined;
    this.el("bekreft-felt-etikett").textContent = felt?.etikett ?? "";
    inn.value = felt?.verdi ?? "";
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
        inn.onkeydown = null;
        ok({ ja: v, verdi: inn.value.trim() });
      };
      jaKnapp.onclick = () => {
        svar(true);
      };
      neiKnapp.onclick = () => {
        svar(false);
      };
      inn.onkeydown = (e) => {
        if (e.key === "Enter") svar(true);
      };
    });
  }

  // --- Hva som står om tabellen ---

  /** Etter en kort pause: vis hva som står om tabellen, og (når markeringen har flyttet seg) skjul gamle meldinger. */
  private planleggInfo(markeringEndret = true): void {
    clearTimeout(this.infoTidtaker);
    this.infoTidtaker = setTimeout(() => {
      void this.visHentetInfo();
      if (markeringEndret) void this.markeringFlyttet();
    }, 150);
  }

  /**
   * Brukeren har markert noe annet: meldingen om det forrige skjules (men ikke mens en jobb pågår eller et
   * spørsmål venter), og «Berik kolonne» leser den nye markeringen.
   */
  private erOpptatt(): boolean {
    return this.opptatt;
  }

  private async markeringFlyttet(): Promise<void> {
    if (this.opptatt || this.el("innhold").hidden) return;
    const endret = await this.vakt.erEndret();
    // En jobb kan ha startet mens markeringen ble lest; da står meldingen, og jobben setter utgangspunktet selv.
    if (!endret || this.erOpptatt()) return;
    this.skjulMelding();
    if (this.fane === "berik") await this.jobb(() => this.lesMarkering(true).then(() => undefined));
  }

  /** Parameterne slik brukeren skjønner dem: «Stiftet fra og med: 01.01.2000». */
  private parameterLinjer(meta: TabellMetadata): string[] {
    const def = this.katalog.find((o) => o.id === meta.sporringId)?.parametere ?? [];
    const linjer = Object.entries(meta.parametre).map(([navn, verdi]) => {
      const etikett = def.find((p) => p.navn === navn)?.beskrivelse || navn;
      return `${etikett}: ${visVerdi(verdi)}`;
    });
    return linjer.length > 0 ? linjer : ["Ingen parametere"];
  }

  private tidTekst(tid: string): string {
    const d = new Date(tid);
    return Number.isNaN(d.getTime()) ? tid : d.toLocaleString("nb-NO", { dateStyle: "short", timeStyle: "short" });
  }

  /** Teksten som legges som merknad på den første overskriften i en hentet tabell. */
  private tabellMerknad(meta: TabellMetadata): string {
    return [
      `Spørring: ${meta.sporringNavn}`,
      `Parametere: ${this.parameterLinjer(meta).join("; ")}`,
      `Formål: ${visVerdi(meta.formaal)}`,
      `Hentet: ${this.tidTekst(meta.tid)}`,
      `Rader: ${meta.antallRader === undefined ? "–" : String(meta.antallRader)}${meta.avkortet ? " (avkortet)" : ""}`,
      `Kjørings-ID: ${meta.kjoringId}`,
    ].join("\n");
  }

  private async visHentetInfo(): Promise<void> {
    const lop = ++this.infoLop;
    const boks = this.el("hentet-info");
    let funnet: { tabell: TabellInfo; meta: TabellMetadata } | null = null;
    try {
      const tabell = await this.a.excel.aktivTabell();
      const meta = tabell ? await this.a.excel.lesMetadata(tabell.id) : null;
      if (tabell && meta) funnet = { tabell, meta };
    } catch {
      funnet = null;
    }
    if (lop !== this.infoLop) return;
    if (!funnet) {
      boks.hidden = true;
      boks.replaceChildren();
      return;
    }
    const { meta } = funnet;
    const tittel = document.createElement("strong");
    tittel.textContent = `Hentet med Datasheet: «${meta.sporringNavn}»`;
    const liste = document.createElement("dl");
    const rad = (navn: string, verdi: string[]): void => {
      const dt = document.createElement("dt");
      dt.textContent = navn;
      liste.append(dt);
      for (const v of verdi) {
        const dd = document.createElement("dd");
        dd.textContent = v;
        liste.append(dd);
      }
    };
    rad("Parametere", this.parameterLinjer(meta));
    rad("Formål", [visVerdi(meta.formaal)]);
    rad("Hentet", [this.tidTekst(meta.tid)]);
    rad("Rader", [
      meta.antallRader === undefined ? "Ikke kjent" : raderTekst(meta.antallRader),
      meta.avkortet === undefined ? "" : meta.avkortet ? "Svaret var avkortet: det finnes flere rader enn du fikk." : "Svaret var ikke avkortet.",
    ].filter(Boolean));
    rad("Kjørings-ID", [meta.kjoringId]);
    boks.replaceChildren(tittel, liste);
    boks.hidden = false;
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
      ? [o.beskrivelse, o.krever_formaal ? "Krever formål." : "", `Høyst ${raderTekst(o.maks_rader)}.`].filter(Boolean).join(" ")
      : "";
    for (const p of o?.parametere ?? []) skjema.append(this.lagFelt(p));
    this.oppdaterFormaalFelt();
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

  /** Metadataene som lagres ved tabellen, med størrelsen den ble skrevet med. */
  private metadata(o: KatalogOppforing, parametre: Record<string, unknown>, formaal: string | null, svar: Kjoring, tabell: TabellInfo): TabellMetadata {
    return {
      versjon: 1,
      sporringId: o.id,
      sporringNavn: o.navn,
      parametre,
      formaal,
      kjoringId: svar.kjoring_id,
      tid: this.na().toISOString(),
      antallRader: svar.antall_rader,
      avkortet: svar.avkortet,
      skrevet: { rader: tabell.omrade.rader, kolonner: tabell.omrade.kolonner },
    };
  }

  /** Lagrer metadataene, legger en merknad på tabellens første overskrift og viser opplysningene. */
  private async registrerTabell(tabell: TabellInfo, meta: TabellMetadata): Promise<void> {
    await this.a.excel.lagreMetadata(tabell.id, meta);
    const merknad: Merknad = { rad: tabell.omrade.rad, kolonne: tabell.omrade.kolonne, tekst: this.tabellMerknad(meta) };
    await this.a.excel.leggMerknader(tabell.omrade.ark, [merknad]);
    await this.visHentetInfo();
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
    const tabell = await skrivTabell(this.a.excel, ark, 0, 0, svar.kolonner, svar.rader, await tabellnavn(this.a.excel, o.navn), undefined, svar.kolonnetyper);
    await this.registrerTabell(tabell, this.metadata(o, v.parametre, formaal, svar, tabell));
    await this.a.excel.aktiverArk(ark);
    this.visResultat(svar, `Hentet ${raderTekst(svar.antall_rader)} til arket «${ark}».`);
  }

  private visResultat(svar: Kjoring, tekst: string): void {
    if (svar.avkortet) {
      const forste = svar.antall_rader === 1 ? "den første raden" : `de første ${String(svar.antall_rader)} radene`;
      this.vis("advarsel", {
        tittel: "Svaret er avkortet",
        tekst: `${tekst} Det finnes flere rader, men du fikk bare ${forste}, som er grensen for tilgangen din.`,
        rad: "Snevr inn søket (for eksempel en kortere periode) for å få med alt.",
        kjoringId: svar.kjoring_id,
      });
    } else {
      this.vis("ok", { tittel: "Ferdig", tekst, rad: "", kjoringId: svar.kjoring_id });
    }
  }

  // --- Berik kolonne ---

  /**
   * Leser markeringen og lister berikelsene. Gir true når en berikelse kan kjøres (eller velges).
   * `stille`: ingen melding om manglende nøkler eller berikelser; teksten under overskriften sier det.
   */
  private async lesMarkering(stille = false): Promise<boolean> {
    this.markering = null;
    this.el("berikelse-felt").hidden = true;
    this.el("berik-knapp").hidden = true;
    this.el("markering-advarsel").hidden = true;
    this.oppdaterFormaalFelt();
    const m = await this.a.excel.lesMarkering();
    const kolonne = m.verdier.map((r) => r[0] ?? null);
    const analyse = analyser(kolonne);
    const adresse = `${celleadresse(m.rad, m.kolonne)}:${celleadresse(m.rad + m.rader - 1, m.kolonne)}`;
    const info = this.el("markering-info");
    if (analyse.type === null) {
      info.textContent = `Fant ingen fødselsnumre, organisasjonsnumre eller kontonumre i ${adresse}.`;
      if (!stille) this.vis("advarsel", { tittel: "Ingen nøkler", tekst: info.textContent, rad: "Marker cellene med nøklene og prøv igjen.", kjoringId: null });
      return false;
    }
    const gyldige = analyse.verdier.length - analyse.antallUgyldige;
    const deler = [
      `Fant ${antall(gyldige, NOKKELNAVN_ENTALL[analyse.type], NOKKELNAVN[analyse.type])} i ${adresse}`,
      analyse.overskrift ? "første rad er overskrift" : "",
      analyse.antallTomme ? `${antall(analyse.antallTomme, "tom celle", "tomme celler")} hoppes over` : "",
      analyse.antallUgyldige ? `${String(analyse.antallUgyldige)} ser ${analyse.antallUgyldige === 1 ? "ugyldig" : "ugyldige"} ut` : "",
      m.kolonner > 1 ? "bare første kolonne brukes" : "",
    ].filter(Boolean);
    info.textContent = `${deler.join(", ")}.`;
    const type = analyse.type;
    this.berikelser = await this.berikelsesminne.hent(type, () => this.api.katalog(type));
    const velg = this.el<HTMLSelectElement>("berikelse");
    velg.replaceChildren();
    for (const o of this.berikelser) velg.append(new Option(o.navn, String(o.id)));
    const husket = this.sisteBerikelse.hent(type, this.berikelser.map((o) => o.id));
    if (husket !== undefined) velg.value = String(husket);
    if (this.berikelser.length === 0) {
      const tekst = `Du har ingen berikelser for ${NOKKELNAVN[type]}.`;
      if (stille) info.textContent = `${info.textContent} ${tekst}`;
      else this.vis("advarsel", { tittel: "Ingen berikelser", tekst, rad: "Be dataansvarlig om tilgang hvis du trenger det.", kjoringId: null });
      return false;
    }
    // Står markeringen i en tabell fra Datasheet, vil «Oppdater» erstatte den (og det som legges ved siden av).
    let tabellnavnIDatasheet: string | null = null;
    const tabell = await this.a.excel.aktivTabell();
    if (tabell && (await this.a.excel.lesMetadata(tabell.id))) {
      tabellnavnIDatasheet = tabell.navn;
      const adv = this.el("markering-advarsel");
      adv.textContent = `Markeringen ligger i tabellen «${tabell.navn}», som er hentet med Datasheet. «Oppdater» erstatter hele tabellen og vil overskrive kolonnene du legger til her.`;
      adv.hidden = false;
    }
    this.markering = { markering: { ...m, kolonner: 1, verdier: kolonne.map((v) => [v]) }, analyse, tabellnavn: tabellnavnIDatasheet };
    this.el("berikelse-felt").hidden = false;
    this.el("berik-knapp").hidden = false;
    this.visBerikelse();
    this.skjulMelding();
    return true;
  }

  private visBerikelse(): void {
    const o = this.valgtBerikelse();
    this.el("berikelse-beskrivelse").textContent = o ? [o.beskrivelse, o.krever_formaal ? "Krever formål." : ""].filter(Boolean).join(" ") : "";
    this.oppdaterFormaalFelt();
  }

  /** Husker den valgte berikelsen for nøkkeltypen i markeringen. */
  private husk(): void {
    const type = this.markering?.analyse.type;
    const o = this.valgtBerikelse();
    if (type && o) this.sisteBerikelse.sett(type, o.id);
  }

  private husketBerikelse(): boolean {
    const type = this.markering?.analyse.type;
    return !!type && this.sisteBerikelse.hent(type, this.berikelser.map((o) => o.id)) !== undefined;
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
    this.husk();
    if (valgt.tabellnavn !== null) {
      const ja = await this.bekreft(
        `Markeringen ligger i tabellen «${valgt.tabellnavn}», som er hentet med Datasheet. Trykker du «Oppdater» på tabellen senere, blir den erstattet, og kolonnene du legger til her kan bli overskrevet. Vil du berike likevel?`,
        "Berik likevel",
      );
      if (!ja) {
        this.vis("advarsel", { tittel: "Avbrutt", tekst: "Ingenting er endret i arket.", rad: "", kjoringId: null });
        return;
      }
    }
    const celler = m.verdier.map((r) => r[0] ?? null);
    this.vis("ok", { tittel: "Beriker …", tekst: antall(analyse.verdier.length, "nøkkel", "nøkler"), rad: "", kjoringId: null });
    const svar: Kjoring[] = [];
    for (const bolk of del(analyse.verdier, this.a.oppsett.maksNoklerPerKall)) svar.push(await this.api.berik(o.id, bolk, formaal));
    const utfall = koble(celler, analyse, svar);
    const ider = svar.map((s) => s.kjoring_id);

    // De nye kolonnene står rett til høyre for markeringen og skal alltid ha overskrift. Har markeringen
    // ingen overskriftsrad, brukes raden over hvis den er ledig; ellers spørres brukeren om å sette inn en rad.
    const kol = m.kolonne + m.kolonner;
    const bredde = utfall.kolonner.length;
    const data = analyse.overskrift ? utfall.rader.slice(1) : utfall.rader;
    let overskriftRad = m.rad;
    let forsteCelle = m.rad;
    let settInnRad = false;
    // Overskriften på nøkkelkolonnen (B24): skrives i overskriftsraden, og bare i en celle som er tom.
    let nokkelOverskrift: string | null = null;
    const standardOverskrift = analyse.type === null ? "" : NOKKELOVERSKRIFT[analyse.type];
    if (!analyse.overskrift) {
      const ledig = m.rad > 0 && (await this.a.excel.lesOmrade({ ark: m.ark, rad: m.rad - 1, kolonne: kol, rader: 1, kolonner: bredde })).flat().every((v) => v === null);
      if (ledig) {
        overskriftRad = m.rad - 1;
        nokkelOverskrift = standardOverskrift;
      } else {
        const svarRad = await this.sporr(
          "Det er ingen ledig rad over markeringen til overskriftene på de nye kolonnene. Sette inn en overskriftsrad?",
          "Sett inn rad",
          "Avbryt",
          { etikett: "Overskrift på kolonnen med nøklene", verdi: standardOverskrift },
        );
        if (!svarRad.ja) {
          this.vis("advarsel", { tittel: "Avbrutt", tekst: "Ingenting er endret i arket. De nye kolonnene trenger en overskrift.", rad: "Gjør plass til en overskriftsrad over markeringen, eller svar ja på spørsmålet.", kjoringId: ider[0] ?? null });
          return;
        }
        settInnRad = true;
        forsteCelle = m.rad + 1;
        nokkelOverskrift = svarRad.verdi;
      }
    }
    // Det som står i kolonnene fra før (før eventuell innsetting av overskriftsrad).
    const sjekkRad = settInnRad ? m.rad : overskriftRad;
    const sjekkRader = settInnRad ? data.length : data.length + 1;
    const eksisterende = await this.a.excel.lesOmrade({ ark: m.ark, rad: sjekkRad, kolonne: kol, rader: sjekkRader, kolonner: bredde });
    const settInnKolonner = eksisterende.flat().some((v) => v !== null);
    if (settInnKolonner) {
      const ja = await this.bekreft(
        `Det står allerede data i kolonnene til høyre for markeringen. Vil du sette inn ${antall(bredde, "ny kolonne", "nye kolonner")}? Ingenting blir overskrevet; det som står der nå, flyttes til høyre.`,
        `Sett inn ${antall(bredde, "kolonne", "kolonner")}`,
      );
      if (!ja) {
        this.vis("advarsel", { tittel: "Avbrutt", tekst: "Ingenting er endret i arket.", rad: "", kjoringId: ider[0] ?? null });
        return;
      }
    }
    if (settInnRad) await this.a.excel.settInnRad(m.ark, m.rad);
    if (settInnKolonner) await this.a.excel.settInnKolonner(m.ark, kol, bredde);
    const f = forbered(utfall.kolonner, utfall.typer, data);
    await skrivOmrade(this.a.excel, m.ark, overskriftRad, kol, [utfall.kolonner, ...f.rader], undefined, f.formater);
    const skrevetNokkelOverskrift = nokkelOverskrift !== null && (await skrivNokkelOverskrift(this.a.excel, m.ark, overskriftRad, m.kolonne, nokkelOverskrift));
    if (utfall.ugyldige.length) {
      await this.a.excel.merk(m.ark, utfall.ugyldige.map((i) => ({ rad: forsteCelle + i, kolonne: kol + bredde - 1 })));
    }
    // Hver overskrift sier hvor verdiene kommer fra (statuskolonnen kommer fra tillegget selv).
    const kilde = `Fra «${o.navn}»\nKjørings-ID: ${ider.join(", ")}`;
    const merknader: Merknad[] = (utfall.harStatus ? utfall.kolonner.slice(0, -1) : utfall.kolonner).map((_, j) => ({ rad: overskriftRad, kolonne: kol + j, tekst: kilde }));
    const utfallMerknader = await this.a.excel.leggMerknader(m.ark, merknader);
    const tekst = [
      `${String(utfall.antallTreff)} med treff`,
      utfall.antallUtenTreff ? `${String(utfall.antallUtenTreff)} uten treff` : "",
      utfall.antallFlereTreff ? `${String(utfall.antallFlereTreff)} med flere treff (ikke fylt ut – bruk Hent data)` : "",
      utfall.ugyldige.length ? `${String(utfall.ugyldige.length)} ${utfall.ugyldige.length === 1 ? "ugyldig" : "ugyldige"} (merket i kolonnen ${utfall.kolonner.at(-1) ?? ""})` : "",
    ].filter(Boolean);
    this.vis(utfall.ugyldige.length ? "advarsel" : "ok", {
      tittel: "Kolonnen er beriket",
      tekst: `${tekst.join(", ")}.`,
      rad: [
        this.berikelser.length > 1 ? `Beriket med «${o.navn}».` : "",
        svar.some((s) => s.avkortet) ? "Svaret ble avkortet ved radgrensen; noen nøkler kan mangle treff." : "",
        settInnRad ? "Det er satt inn en overskriftsrad over markeringen." : "",
        skrevetNokkelOverskrift ? `«${nokkelOverskrift ?? ""}» er skrevet som overskrift over nøklene.` : "",
        utfallMerknader.mangler.length > 0
          ? `Excel kunne ikke legge merknad på ${utfallMerknader.mangler.map((x) => celleadresse(x.rad, x.kolonne)).join(", ")}; merknaden mangler der (en gammel er forsøkt slettet). Kjørings-ID-en står her og i loggen.`
          : "",
      ].filter(Boolean).join(" "),
      kjoringId: ider.join(", "),
    });
  }

  // --- Oppdater ---

  private async finnHentetTabell(): Promise<{ tabell: TabellInfo; meta: TabellMetadata } | null> {
    const tabell = await this.a.excel.aktivTabell();
    const info = this.el("tabell-info");
    this.oppdaterKreverFormaal = null;
    if (!tabell) {
      info.textContent = "Ingen tabell er markert. Marker en celle i en tabell du har hentet med Datasheet.";
      this.oppdaterFormaalFelt();
      return null;
    }
    const meta = await this.a.excel.lesMetadata(tabell.id);
    if (!meta) {
      info.textContent = "Tabellen er ikke hentet med Datasheet, og kan ikke oppdateres her.";
      this.oppdaterFormaalFelt();
      return null;
    }
    // Boksen «Hentet med Datasheet» sier allerede spørring, tid og formål; linjen her ville bare gjentatt det.
    info.textContent = "";
    await this.visHentetInfo();
    // Kjenner vi ikke spørringen (ikke i katalogen), viser vi feltet for å være på den sikre siden.
    this.oppdaterKreverFormaal = this.katalog.find((o) => o.id === meta.sporringId)?.krever_formaal ?? true;
    this.oppdaterFormaalFelt();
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
    // Er tabellen endret siden den ble skrevet (f.eks. noe limt inn rett under, så Excel utvidet den),
    // vil «Oppdater» slette det. Spør før noe kjøres eller erstattes.
    const s = meta.skrevet;
    if (s && (tabell.omrade.rader !== s.rader || tabell.omrade.kolonner !== s.kolonner)) {
      const ja = await this.bekreft(
        `Tabellen er endret siden den ble hentet: den hadde ${raderTekst(s.rader - 1)} og ${antall(s.kolonner, "kolonne", "kolonner")}, og har nå ${raderTekst(tabell.omrade.rader - 1)} og ${antall(tabell.omrade.kolonner, "kolonne", "kolonner")}. «Oppdater» erstatter hele tabellen, og det du har limt inn eller lagt til i den, blir slettet. Vil du erstatte tabellen?`,
        "Erstatt tabellen",
      );
      if (!ja) {
        this.vis("advarsel", { tittel: "Ikke oppdatert", tekst: "Tabellen er uendret, og ingen kjøring er gjort.", rad: "Flytt det du har limt inn ut av tabellen, og prøv igjen.", kjoringId: null });
        return;
      }
    }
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
      const ny = await skrivTabell(this.a.excel, ark, 0, 0, svar.kolonner, svar.rader, await tabellnavn(this.a.excel, o.navn), undefined, svar.kolonnetyper);
      await this.a.excel.slettMetadata(tabell.id);
      await this.registrerTabell(ny, this.metadata(o, meta.parametre, formaal, svar, ny));
      await this.a.excel.aktiverArk(ark);
      await this.finnHentetTabell();
      this.visResultat(svar, `Det nye svaret med ${raderTekst(svar.antall_rader)} ligger på arket «${ark}». Den gamle tabellen er ikke endret.`);
      return;
    }
    await this.a.excel.fjernTabell(tabell.id);
    await this.a.excel.slettMetadata(tabell.id);
    const ny = await skrivTabell(this.a.excel, gammel.ark, gammel.rad, gammel.kolonne, svar.kolonner, svar.rader, tabell.navn, undefined, svar.kolonnetyper);
    await this.registrerTabell(ny, this.metadata(o, meta.parametre, formaal, svar, ny));
    await this.finnHentetTabell();
    this.visResultat(svar, `Tabellen er oppdatert med ${raderTekst(svar.antall_rader)}.`);
  }
}
