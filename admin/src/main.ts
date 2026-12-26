// Admin-web: analytikere lager og tester spørringer, dataansvarlige godkjenner og styrer tilgang,
// og styring ser i loggen. Serveres av API-et under /admin/ (B5); snakker bare med API-et og
// identitetsleverandøren.
import { hentOppsett } from "@tillegg/oppsett";
import { IkkeInnlogget, type Palogging } from "@tillegg/palogging/flate";
import { erInnloggingsretur, fullforInnloggingsretur } from "@tillegg/palogging/retur";
import { lagPalogging } from "@tillegg/palogging/velg";
import { sprettopp } from "@tillegg/palogging/vindu";
import { Api, type Meg, type Rolle } from "./api";
import { erstatt, h } from "./dom";
import { hentSprak, oversettTre, settSprak, startSprakObservator, type Sprak } from "./i18n";
import type { Kontekst } from "./kontekst";
import { avvikside } from "./sider/avvik";
import { databaseside } from "./sider/databaser";
import { loggside } from "./sider/logg";
import { overvaketside } from "./sider/overvaket";
import { godkjenningsliste, sporringsliste } from "./sider/sporringer";
import { nySporring, sporringside } from "./sider/sporring";
import { statistikkside } from "./sider/statistikk";
import { styringsloggside, verifiseringsside } from "./sider/styringslogg";
import "./stil.css";

interface Rute {
  sti: string;
  tittel: string;
  roller: Rolle[];
  vis(k: Kontekst, el: HTMLElement, id?: number, arg?: string): Promise<void> | void;
  meny?: boolean;
}

const RUTER: Rute[] = [
  { sti: "sporringer", tittel: "Spørringer", roller: ["analytiker", "dataansvarlig"], vis: sporringsliste, meny: true },
  { sti: "databaser", tittel: "Databaser", roller: ["analytiker", "dataansvarlig"], vis: databaseside, meny: true },
  { sti: "godkjenning", tittel: "Til godkjenning", roller: ["dataansvarlig"], vis: godkjenningsliste, meny: true },
  { sti: "logg", tittel: "Logg", roller: ["styring"], vis: loggside, meny: true },
  { sti: "verifisering", tittel: "Verifisering", roller: ["styring"], vis: verifiseringsside, meny: true },
  { sti: "statistikk", tittel: "Statistikk", roller: ["styring"], vis: statistikkside, meny: true },
  { sti: "avvik", tittel: "Avvik", roller: ["styring", "dataansvarlig"], vis: avvikside, meny: true },
  { sti: "overvaket", tittel: "Overvåkede nøkler", roller: ["dataansvarlig"], vis: overvaketside, meny: true },
  { sti: "styringslogg", tittel: "Styringslogg", roller: ["styring"], vis: styringsloggside, meny: true },
  { sti: "ny", tittel: "Ny spørring", roller: ["analytiker"], vis: nySporring },
  { sti: "sporring", tittel: "Spørring", roller: ["analytiker", "dataansvarlig"], vis: (k, el, id) => sporringside(k, el, id ?? 0) },
];

function tolkSti(hash: string): { sti: string; id?: number; arg?: string } {
  const [sti = "", arg] = hash.replace(/^#\/?/, "").split("/");
  const n = Number(arg);
  const rest = arg ? { arg } : {};
  return Number.isInteger(n) && n > 0 ? { sti, id: n, ...rest } : { sti, ...rest };
}

class AdminWeb {
  private api: Api;
  private meg: Meg | null = null;
  private readonly topp = h("header", { class: "topp" });
  private readonly meldinger = h("div", { class: "meldinger", role: "status", "aria-live": "polite" });
  private readonly innhold = h("main", { class: "innhold" });

  constructor(
    private readonly rot: HTMLElement,
    private readonly palogging: Palogging,
  ) {
    this.api = new Api(palogging);
    erstatt(rot, this.topp, this.meldinger, this.innhold);
    window.addEventListener("hashchange", () => void this.visSide());
  }

  async start(): Promise<void> {
    try {
      await this.palogging.hentToken(false);
      await this.hentMeg();
    } catch (e) {
      if (!(e instanceof IkkeInnlogget)) this.melding(String(e), "feil");
    }
    this.tegn();
  }

  private async hentMeg(): Promise<void> {
    this.meg = await this.api.get<Meg>("/meg");
  }

  private melding = (tekst: string, type: "ok" | "feil" = "ok"): void => {
    erstatt(
      this.meldinger,
      h("p", { class: `melding ${type}`, "data-testid": `melding-${type}` }, tekst, " ", h("button", { class: "lukk", "aria-label": "Lukk", onclick: () => { this.meldinger.replaceChildren(); } }, "×")),
    );
  };

  private tegn(): void {
    const meg = this.meg;
    if (!meg) {
      erstatt(this.topp, h("strong", {}, "Datasheet"), h("span", { class: "fyll" }));
      erstatt(
        this.innhold,
        h("section", { class: "kort smal" },
          h("h1", {}, "Admin og styring"),
          h("p", {}, "Logg inn med jobbkontoen din."),
          h("button", { class: "primar", onclick: () => void this.loggInn() }, "Logg inn"),
        ),
      );
      return;
    }
    const brand = h(
      "a",
      {
        class: "topp-brand",
        href: this.palogging.type === "demo" ? "/demo/" : "#/sporringer",
        title: this.palogging.type === "demo" ? "Tilbake til demo-forsiden" : "Til spørringer",
      },
      h("span", { class: "topp-merke", "aria-hidden": "true" }, h("span", {}), h("span", {}), h("span", {}), h("span", {})),
      "Datasheet",
    );
    const aktivtSprak = hentSprak();
    const byttSprak = (ny: Sprak): void => {
      if (ny === hentSprak()) return;
      settSprak(ny);
      this.tegn();
    };
    const sprakVelger = h(
      "div",
      { class: "sprak-velger", role: "group", "aria-label": "Velg språk" },
      h("button", { type: "button", class: aktivtSprak === "no" ? "aktiv" : "", "aria-pressed": String(aktivtSprak === "no"), onclick: () => { byttSprak("no"); } }, "NO"),
      h("button", { type: "button", class: aktivtSprak === "en" ? "aktiv" : "", "aria-pressed": String(aktivtSprak === "en"), onclick: () => { byttSprak("en"); } }, "EN"),
    );
    const meny = RUTER.filter((r) => r.meny && r.roller.some((x) => meg.roller.includes(x)));
    erstatt(
      this.topp,
      brand,
      h("nav", { "aria-label": "Hovedmeny" }, meny.map((r) => h("a", { href: `#/${r.sti}`, "data-sti": r.sti }, r.tittel))),
      h("span", { class: "fyll" }),
      this.palogging.type === "demo" ? h("a", { class: "topp-demo-lenke", href: "/demo/" }, "← Demo-forside") : null,
      sprakVelger,
      h("span", { "data-testid": "bruker" }, `Innlogget som ${meg.bruker}`),
      h("button", { onclick: () => void this.loggUt() }, "Logg ut"),
    );
    startSprakObservator(document.body);
    oversettTre(this.topp);
    void this.visSide();
  }

  private async loggInn(): Promise<void> {
    try {
      await this.palogging.hentToken(true);
      await this.hentMeg();
      this.meldinger.replaceChildren();
    } catch (e) {
      this.melding(e instanceof Error ? e.message : String(e), "feil");
    }
    this.tegn();
  }

  private async loggUt(): Promise<void> {
    await this.palogging.loggUt();
    this.meg = null;
    window.location.hash = "";
    this.tegn();
  }

  private async visSide(): Promise<void> {
    const meg = this.meg;
    if (!meg) return;
    if (meg.roller.length === 0) {
      erstatt(
        this.innhold,
        h("section", { class: "kort smal", "data-testid": "ingen-rolle" },
          h("h1", {}, "Ingen tilgang"),
          h("p", {}, "Du har ingen rolle i admin eller styring. Spør IT om du skal ha tilgang."),
        ),
      );
      return;
    }
    let { sti, id, arg } = tolkSti(window.location.hash);
    let rute = RUTER.find((r) => r.sti === sti);
    if (!rute) {
      rute = RUTER.find((r) => r.meny && r.roller.some((x) => meg.roller.includes(x)));
      if (!rute) return;
      sti = rute.sti;
      id = undefined;
      arg = undefined;
      history.replaceState(null, "", `#/${sti}`);
    }
    for (const a of this.topp.querySelectorAll("nav a")) {
      a.toggleAttribute("aria-current", (a as HTMLElement).dataset.sti === sti);
    }
    document.title = `${rute.tittel} – Datasheet`;
    const side = h("div", { class: "side" });
    erstatt(this.innhold, side);
    if (!rute.roller.some((x) => meg.roller.includes(x))) {
      erstatt(side, h("p", { class: "melding feil" }, `Siden «${rute.tittel}» krever en annen rolle.`));
      return;
    }
    const k: Kontekst = {
      api: this.api,
      meg,
      har: (...roller) => roller.some((x) => meg.roller.includes(x)),
      melding: this.melding,
      naviger: (s) => {
        window.location.hash = `#/${s}`;
      },
    };
    try {
      await rute.vis(k, side, id, arg);
    } catch (e) {
      erstatt(side, h("p", { class: "melding feil" }, e instanceof Error ? e.message : String(e)));
    }
  }
}

async function start(): Promise<void> {
  const rot = document.getElementById("app");
  if (!rot) return;
  try {
    const oppsett = await hentOppsett();
    const tilbake = new URL("palogging.html", window.location.href).toString();
    await new AdminWeb(rot, lagPalogging(oppsett, sprettopp, tilbake)).start();
  } catch (e) {
    rot.textContent = `Admin-web kunne ikke starte: ${e instanceof Error ? e.message : String(e)}`;
  }
}

if (erInnloggingsretur(window.location)) {
  void fullforInnloggingsretur(
    () => import("@azure/msal-browser/redirect-bridge"),
    (tekst) => {
      const rot = document.getElementById("app");
      if (rot) rot.textContent = tekst;
    },
  );
} else {
  void start();
}
