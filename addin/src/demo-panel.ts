import { hentDemoSprak, oversettDemoTre, settDemoSprak, startDemoSprakObservator } from "./demo-sprak";
// Forenklet saksbehandler-panel for demoen:
// - Ingen faner (Hent data / Berik kolonne / Oppdater er fjernet)
// - Velg nøkkeltype -> velg spørring -> huk av kolonner du vil berike med -> Formål (valgfritt) -> Berik
import { ApiKlient, type KatalogOppforing } from "./api";
import { analyser, del, koble } from "./berik";
import type { Celleverdi, ExcelFlate } from "./excel/flate";
import { forklar } from "./feil";
import { NOKKELNAVN_ENTALL, NOKKELTYPER, type Nokkeltype } from "./nokkeltyper";
import type { Oppsett } from "./oppsett";
import type { Palogging } from "./palogging/flate";

export interface DemoPanelAvhengigheter {
  excel: ExcelFlate;
  palogging: Palogging;
  oppsett: Oppsett;
}

const PEN_KOLONNE: Record<string, string> = {
  fornavn: "Fornavn",
  etternavn: "Etternavn",
  fodselsdato: "Fødselsdato",
  adresse: "Adresse",
  postnr: "Postnr",
  poststed: "Poststed",
  navn: "Navn",
  orgform: "Org.form",
  bransje: "Bransje",
  merke: "Merke",
  modell: "Modell",
  arsmodell: "Årsmodell",
  drivstoff: "Drivstoff",
  eu_frist: "EU-frist",
  siste_km: "Siste km-stand",
  eier_navn: "Eier",
  eier_fnr: "Eier (fnr)",
  disponent_navn: "Disponent",
  disponent_fnr: "Disponent (fnr)",
  sivilstatus: "Sivilstatus",
  relasjoner: "Relasjoner (familie)",
  segment: "Segment",
  lojalitetsniva: "Lojalitetsnivå",
  total_omsetning_nok: "Totalomsetning (NOK)",
  antall_ordre: "Antall ordre",
  kategori: "Kategori",
  pris_nok: "Pris (NOK)",
  lagerantall: "Lagerantall",
  leverandor: "Leverandør",
  engasjement_id: "Engasjement-ID",
  produkttype: "Produkttype",
  ramme_nok: "Ramme (NOK)",
  saldo_nok: "Saldo (NOK)",
  rente_pst: "Rente (%)",
  status: "Status",
  bank: "Bank",
  kontotype: "Kontotype",
  antall_inn_90d: "Antall inn (90d)",
  antall_ut_90d: "Antall ut (90d)",
  sum_inn_90d_nok: "Sum inn 90d (NOK)",
  sum_ut_90d_nok: "Sum ut 90d (NOK)",
  antall_utland_90d: "Utland (90d)",
  koblingstype: "Koblingstype",
  relasjon_detalj: "Relasjon",
  koblet_navn: "Koblet person",
  via_orgnr: "Via org.nr",
  kontonummer: "Kontonummer",
  opprettet: "Opprettet",
  gyldig_fra: "Gyldig fra",
  gyldig_til: "Gyldig til",
};

function visKolonneNavn(k: string): string {
  return PEN_KOLONNE[k] ?? k.replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase());
}

export class DemoBerikPanel {
  private readonly api: ApiKlient;
  private katalog: KatalogOppforing[] = [];
  private valgtType: Nokkeltype = "kontonr";
  private valgtSporringId: number | null = null;
  private valgteKolonner = new Set<string>();
  private kjorer = false;

  private typeVelger: HTMLSelectElement | null = null;
  private sporringFelt: HTMLElement | null = null;
  private sporringVelger: HTMLSelectElement | null = null;
  private kolonneBoks: HTMLElement | null = null;
  private formaalInput: HTMLInputElement | null = null;
  private berikKnapp: HTMLButtonElement | null = null;
  private statusBoks: HTMLElement | null = null;

  constructor(
    private readonly rot: HTMLElement,
    private readonly d: DemoPanelAvhengigheter,
  ) {
    this.api = new ApiKlient(d.oppsett.api, d.palogging);
  }

  async start(): Promise<void> {
    this.tegnSkall();
    try {
      await this.d.palogging.hentToken(true);
      const alle = await this.api.katalog();
      // Kun berikelsesspørringer (de som tar inn en nøkkeltype). «Hent data» brukes ikke.
      this.katalog = alle.filter((s) => s.inn_nokkeltype !== null);
      this.oppdaterTyper();
    } catch (e) {
      this.visStatus("feil", forklar(e).tekst);
    }
  }

  settNokkeltype(type: Nokkeltype): void {
    if (this.valgtType === type) return;
    this.valgtType = type;
    if (this.typeVelger) this.typeVelger.value = type;
    this.oppdaterSporringer();
  }

  private sporringerForType(type: Nokkeltype): KatalogOppforing[] {
    const liste = this.katalog.filter((s) => s.inn_nokkeltype === type);
    // Prioriter hovedspørringene øverst for sømløs krysskobling (Konto -> Eier-fnr -> Person & relasjoner).
    const prio = (navn: string): number => {
      if (navn.startsWith("Kontoeier og disponent")) return 0;
      if (navn.startsWith("Personinfo og relasjoner")) return 0;
      return 1;
    };
    return [...liste].sort((a, b) => prio(a.navn) - prio(b.navn));
  }

  private valgtSporring(): KatalogOppforing | null {
    const liste = this.sporringerForType(this.valgtType);
    return liste.find((s) => s.id === this.valgtSporringId) ?? liste[0] ?? null;
  }

  private tegnSkall(): void {
    this.rot.innerHTML = `
      <div class="demo-panel">
        <div class="demo-panel-topp">
          <a href="/demo/" class="demo-brand" title="Tilbake til demo-forsiden">
            <span class="demo-mark" aria-hidden="true"><span></span><span></span><span></span><span></span></span>
            <h1>Datasheet</h1>
          </a>
          <div class="demo-topp-hoyre">
            <div class="sprak-velger" role="group" aria-label="Velg språk">
              <button type="button" data-lang="no">NO</button>
              <button type="button" data-lang="en">EN</button>
            </div>
            <a href="/demo/" class="demo-tilbake">← Forside</a>
          </div>
        </div>

        <div class="felt">
          <label for="demo-nokkeltype">Hva vil du berike på?</label>
          <select id="demo-nokkeltype"></select>
        </div>

        <div class="felt" id="demo-sporring-felt">
          <label for="demo-sporring">Spørring</label>
          <select id="demo-sporring"></select>
        </div>

        <div class="felt">
          <div class="demo-kol-topp">
            <label>Kolonner å berike med</label>
            <span class="demo-kol-valg">
              <button type="button" class="lenke" id="demo-velg-alle">Alle</button>
              ·
              <button type="button" class="lenke" id="demo-velg-ingen">Ingen</button>
            </span>
          </div>
          <div id="demo-kolonner" class="demo-kolonner"></div>
        </div>

        <div class="felt">
          <label for="demo-formaal">Formål / saksnummer <span class="dempet-inline">(valgfritt i demo)</span></label>
          <input id="demo-formaal" type="text" placeholder="F.eks. Sak 2026-104">
        </div>

        <button type="button" id="demo-berik-knapp" class="hoved demo-berik-btn">Berik markerte celler</button>
        <div id="demo-status" class="melding" hidden role="status" aria-live="polite"></div>
      </div>`;

    this.typeVelger = this.rot.querySelector<HTMLSelectElement>("#demo-nokkeltype");
    this.sporringFelt = this.rot.querySelector<HTMLElement>("#demo-sporring-felt");
    this.sporringVelger = this.rot.querySelector<HTMLSelectElement>("#demo-sporring");
    this.kolonneBoks = this.rot.querySelector<HTMLElement>("#demo-kolonner");
    this.formaalInput = this.rot.querySelector<HTMLInputElement>("#demo-formaal");
    this.berikKnapp = this.rot.querySelector<HTMLButtonElement>("#demo-berik-knapp");
    this.statusBoks = this.rot.querySelector<HTMLElement>("#demo-status");

    this.typeVelger?.addEventListener("change", () => {
      this.valgtType = (this.typeVelger?.value ?? "regnr") as Nokkeltype;
      this.oppdaterSporringer();
    });
    this.sporringVelger?.addEventListener("change", () => {
      this.valgtSporringId = Number(this.sporringVelger?.value);
      this.oppdaterKolonner();
    });
    this.rot.querySelector("#demo-velg-alle")?.addEventListener("click", () => {
      const s = this.valgtSporring();
      if (!s) return;
      this.valgteKolonner = new Set(s.kolonner ?? []);
      this.tegnKolonner(s);
    });
    this.rot.querySelector("#demo-velg-ingen")?.addEventListener("click", () => {
      const s = this.valgtSporring();
      if (!s) return;
      this.valgteKolonner = new Set();
      this.tegnKolonner(s);
    });
    const aktivtSprak = hentDemoSprak();
    this.rot.querySelectorAll<HTMLButtonElement>(".sprak-velger button").forEach((b) => {
      const erAktiv = b.dataset.lang === aktivtSprak;
      b.classList.toggle("aktiv", erAktiv);
      b.setAttribute("aria-pressed", String(erAktiv));
      b.addEventListener("click", () => {
        const ny = b.dataset.lang === "en" ? "en" : "no";
        if (ny === hentDemoSprak()) return;
        settDemoSprak(ny);
        window.location.reload();
      });
    });
    startDemoSprakObservator(document.body);
    oversettDemoTre(document.body);

    this.berikKnapp?.addEventListener("click", () => {
      void this.kjorBerikelse();
    });
  }

  private oppdaterTyper(): void {
    if (!this.typeVelger) return;
    const tilgjengelige = NOKKELTYPER.filter((t) => this.sporringerForType(t).length > 0);
    this.typeVelger.replaceChildren(
      ...tilgjengelige.map((t) => {
        const opt = document.createElement("option");
        opt.value = t;
        const navn = NOKKELNAVN_ENTALL[t];
        opt.textContent = `${navn.charAt(0).toUpperCase()}${navn.slice(1)} (${t})`;
        return opt;
      }),
    );
    if (!tilgjengelige.includes(this.valgtType) && tilgjengelige[0]) {
      this.valgtType = tilgjengelige[0];
    }
    this.typeVelger.value = this.valgtType;
    this.oppdaterSporringer();
  }

  private oppdaterSporringer(): void {
    const liste = this.sporringerForType(this.valgtType);
    if (this.sporringVelger) {
      this.sporringVelger.replaceChildren(
        ...liste.map((s) => {
          const opt = document.createElement("option");
          opt.value = String(s.id);
          opt.textContent = s.navn;
          return opt;
        }),
      );
    }
    if (this.sporringFelt) {
      this.sporringFelt.hidden = liste.length <= 1;
    }
    this.valgtSporringId = liste[0]?.id ?? null;
    this.oppdaterKolonner();
  }

  private oppdaterKolonner(): void {
    const s = this.valgtSporring();
    if (!s) return;
    this.valgteKolonner = new Set(s.kolonner ?? []);
    this.tegnKolonner(s);
  }

  private tegnKolonner(s: KatalogOppforing): void {
    if (!this.kolonneBoks) return;
    const kolonner = s.kolonner ?? [];
    if (!kolonner.length) {
      this.kolonneBoks.textContent = "Alle kolonner fra spørringen inkluderes.";
      return;
    }
    this.kolonneBoks.replaceChildren(
      ...kolonner.map((k) => {
        const label = document.createElement("label");
        label.className = "demo-kol-rad";
        const cb = document.createElement("input");
        cb.type = "checkbox";
        cb.value = k;
        cb.checked = this.valgteKolonner.has(k);
        cb.addEventListener("change", () => {
          if (cb.checked) this.valgteKolonner.add(k);
          else this.valgteKolonner.delete(k);
        });
        const span = document.createElement("span");
        span.textContent = visKolonneNavn(k);
        label.append(cb, span);
        return label;
      }),
    );
  }

  private visStatus(type: "ok" | "advarsel" | "feil" | null, tekst = ""): void {
    if (!this.statusBoks) return;
    if (!type) {
      this.statusBoks.hidden = true;
      return;
    }
    this.statusBoks.className = `melding ${type}`;
    this.statusBoks.textContent = tekst;
    this.statusBoks.hidden = false;
  }

  async kjorBerikelse(): Promise<void> {
    if (this.kjorer) return;
    const s = this.valgtSporring();
    if (!s) {
      this.visStatus("feil", "Ingen spørring er valgt.");
      return;
    }
    const tilgjengeligeKol = s.kolonner ?? [];
    if (tilgjengeligeKol.length > 0 && this.valgteKolonner.size === 0) {
      this.visStatus("advarsel", "Huk av minst én kolonne å berike med.");
      return;
    }

    this.kjorer = true;
    if (this.berikKnapp) this.berikKnapp.disabled = true;
    this.visStatus(null);

    try {
      const m = await this.d.excel.lesMarkering();
      if (m.kolonner !== 1) {
        this.visStatus("advarsel", "Marker én kolonne med nøkler i regnearket først.");
        return;
      }
      const celler: Celleverdi[] = m.verdier.map((rad) => rad[0] ?? null);
      const analyse = analyser(celler);

      // Hvis brukeren markerte en kolonne med en annen gjenkjent nøkkeltype, bruk den hvis den finnes.
      if (analyse.type && analyse.type !== this.valgtType && this.sporringerForType(analyse.type).length > 0) {
        this.settNokkeltype(analyse.type);
      }
      const aktivSporring = this.valgtSporring() ?? s;
      const aktiveTilgjengeligeKol = aktivSporring.kolonner ?? [];

      if (!analyse.verdier.length) {
        this.visStatus("advarsel", "De markerte cellene inneholder ingen nøkler.");
        return;
      }

      const formaal = this.formaalInput?.value.trim() || null;
      const bolker = del(analyse.verdier, this.d.oppsett.maksNoklerPerKall);
      const svar = [];
      for (const bolk of bolker) {
        svar.push(await this.api.berik(aktivSporring.id, bolk, formaal, {}));
      }

      const koblet = koble(celler, analyse, svar);

      // Filtrer kolonnene etter brukerens avkrysningsbokser (behold alltid statuskolonnen hvis den har avvik).
      const skalHa = (kol: string, indeks: number): boolean => {
        if (koblet.harStatus && indeks === koblet.kolonner.length - 1) return true;
        if (!aktiveTilgjengeligeKol.length) return true;
        return this.valgteKolonner.has(kol);
      };
      const valgteIndekser = koblet.kolonner
        .map((kol, i) => (skalHa(kol, i) ? i : -1))
        .filter((i) => i >= 0);

      if (!valgteIndekser.length) {
        this.visStatus("advarsel", "Ingen av de valgte kolonnene fantes i svaret.");
        return;
      }

      const filtrerteRader = koblet.rader.map((rad) => valgteIndekser.map((i) => rad[i] ?? null));
      const valgteNavn = valgteIndekser.map((i) => koblet.kolonner[i] ?? "");
      const antallKol = valgteIndekser.length;

      if (!analyse.overskrift && m.rad > 0) {
        // Sjekk eksisterende kolonneoverskrifter i rad 0 til høyre for nøkkelkolonnen,
        // slik at f.eks. «eier_navn» havner i eksisterende eier_navn-kolonne i stedet for i kolonne B.
        const maksSok = 24;
        const rad0 = await this.d.excel.lesOmrade({
          ark: m.ark,
          rad: 0,
          kolonne: m.kolonne + 1,
          rader: 1,
          kolonner: maksSok,
        });
        const eksisterende = rad0[0] ?? [];
        const kolKart = new Map<string, number>();
        let sisteBrukt = -1;
        for (let offset = 0; offset < eksisterende.length; offset++) {
          const v = eksisterende[offset];
          if (v !== null && v !== undefined && String(v).trim() !== "") {
            sisteBrukt = offset;
            kolKart.set(String(v).trim().toLowerCase(), m.kolonne + 1 + offset);
          }
        }
        let nesteLedig = m.kolonne + 1 + sisteBrukt + 1;

        for (let kIdx = 0; kIdx < antallKol; kIdx++) {
          const kolNavn = valgteNavn[kIdx] ?? "";
          const nokkel = kolNavn.trim().toLowerCase();
          let malKol = kolKart.get(nokkel);
          if (malKol === undefined) {
            malKol = nesteLedig++;
            kolKart.set(nokkel, malKol);
            await this.d.excel.skrivBolk(m.ark, 0, malKol, [[kolNavn]], ["tekst"]);
          }
          const kolVerdier: Celleverdi[][] = filtrerteRader.map((rad) => [rad[kIdx] ?? null]);
          await this.d.excel.skrivBolk(m.ark, m.rad, malKol, kolVerdier, ["standard"]);
        }
      } else {
        // Med overskrift (eller markering på rad 0): skriv rett ved siden av nøkkelkolonnen.
        await this.d.excel.skrivBolk(
          m.ark,
          m.rad,
          m.kolonne + 1,
          filtrerteRader,
          Array.from({ length: antallKol }, () => "standard"),
        );
      }

      this.visStatus(
        "ok",
        `Beriket ${String(koblet.antallTreff)} av ${String(analyse.verdier.length)} nøkler (${String(antallKol)} kol.).`,
      );
    } catch (e) {
      this.visStatus("feil", forklar(e).tekst);
    } finally {
      this.kjorer = false;
      if (this.berikKnapp) this.berikKnapp.disabled = false;
    }
  }
}
