// Klienten mot /api/v1 på samme adresse som admin-web. Tokenet kommer fra påloggingen i
// Excel-tillegget (delt kode); ingen andre adresser.
import type { Palogging } from "@tillegg/palogging/flate";

export type Rolle = "analytiker" | "dataansvarlig" | "styring";

export interface Meg {
  bruker_id: string;
  bruker: string;
  navn: string | null;
  grupper: string[];
  roller: Rolle[];
}

export interface Kobling {
  id: number;
  navn: string;
  dialekt: string;
}

export interface Parameter {
  navn: string;
  type: string;
  pakrevd: boolean;
  er_liste: boolean;
  beskrivelse: string;
}

export interface Versjon {
  id: number;
  versjon: number;
  status: string;
  sql: string;
  kobling_id: number;
  kobling: string;
  inn_nokkeltype: string | null;
  dataklasse: string;
  opprettet_av: string;
  opprettet: string;
  godkjent_av: string | null;
  godkjent: string | null;
  parametere: Parameter[];
}

export interface Tilgang {
  ad_gruppe: string;
  visningsnavn: string;
  krever_formaal: boolean;
  maks_rader: number;
}

export interface Gruppe {
  ad_gruppe: string;
  visningsnavn: string;
}

export interface Hendelse {
  versjon_id: number;
  hendelse: string;
  bruker_id: string;
  bruker: string;
  begrunnelse: string | null;
  foreslatte_grupper: Gruppe[];
  tid: string;
}

export interface SporringOversikt {
  id: number;
  navn: string;
  beskrivelse: string;
  domene: string | null;
  eier: string;
  publisert_versjon: number | null;
  til_godkjenning: number | null;
  utkast: number | null;
  antall_tilganger: number;
}

export interface Sporring {
  id: number;
  navn: string;
  beskrivelse: string;
  domene: string | null;
  eier: string;
  versjoner: Versjon[];
  tilganger: Tilgang[];
  hendelser: Hendelse[];
}

export interface VersjonInn {
  sql: string;
  kobling_id: number;
  dataklasse: string;
  inn_nokkeltype: string | null;
  parametere: Parameter[];
}

export interface Testresultat {
  kjoring_id: string;
  kolonner: string[];
  rader: unknown[][];
  avkortet: boolean;
  antall_rader: number;
  ugyldige_nokler: { verdi: string; grunn: string }[] | null;
  advarsler: string[];
}

export interface Loggrad {
  id: number;
  kjoring_id: string;
  tid: string;
  bruker_id: string;
  bruker: string;
  sporring_id: number;
  sporring: string;
  versjon: number;
  status: string;
  test: boolean;
  formaal: string | null;
  antall_rader: number | null;
  varighet_ms: number | null;
  grunn: string | null;
  parametre: Record<string, unknown>;
}

export interface Loggside {
  rader: Loggrad[];
  totalt: number;
  side: number;
  per_side: number;
}

export interface Loggperiode {
  periode: string;
  nokkel_id: string;
  status: string;
  antall_rader: number;
  siste_hash: string;
  ok: boolean;
}

export interface Kjede {
  ok: boolean;
  antall: number;
  siste_hash: string;
  feil_totalt: number;
  feil: { id: number | null; feil: string }[];
  perioder?: Loggperiode[];
}

export interface Verifisering extends Kjede {
  styringslogg: Kjede;
}

export interface Telling {
  noekkel: string;
  navn: string;
  antall: number;
  ok: number;
  avvist: number;
  feil: number;
}

export interface Statistikk {
  fra: string;
  til: string;
  per_sporring: Telling[];
  per_bruker: Telling[];
  per_uke: Telling[];
}

export interface Avvik {
  id: number;
  regel: string;
  alvorlighet: string;
  beskrivelse: string;
  opprettet: string;
  bruker_id: string | null;
  bruker: string;
  kjoring_id: string;
  tid: string;
  sporring_id: number;
  sporring: string;
  behandlet_av: string | null;
  behandlet: string | null;
  behandlet_kommentar: string | null;
}

export interface Styringsrad {
  id: number;
  tid: string;
  bruker_id: string;
  bruker: string;
  handling: string;
  detaljer: Record<string, unknown>;
  antall_rader: number | null;
}

export interface OvervaketListe {
  liste: string;
  nokkeltype: string;
  antall: number;
  opprettet: string;
}

/** En feil fra API-et eller nettet. `status` er 0 når API-et ikke kunne nås. */
export class ApiFeil extends Error {
  constructor(
    readonly status: number,
    melding: string,
  ) {
    super(melding);
  }
}

/** Gjør FastAPI-feil om til én norsk setning. */
export function feiltekst(status: number, kropp: unknown): string {
  const d = (kropp as { detail?: unknown } | null)?.detail;
  if (typeof d === "string") return d;
  if (Array.isArray(d)) {
    const deler = d.map((x: unknown) => {
      const f = x as { loc?: unknown[]; msg?: unknown };
      const felt = Array.isArray(f.loc) ? f.loc.filter((l) => l !== "body").join(".") : "";
      const msg = typeof f.msg === "string" ? f.msg.replace(/^Value error, /, "") : "ugyldig verdi";
      return felt ? `${felt}: ${msg}` : msg;
    });
    if (deler.length) return deler.join("; ");
  }
  if (status === 401) return "Innloggingen har gått ut. Logg inn på nytt.";
  if (status === 403) return "Du har ikke tilgang til dette.";
  if (status === 404) return "Finnes ikke.";
  return `Noe gikk galt (HTTP ${String(status)}).`;
}

type Metode = "GET" | "POST" | "PUT" | "PATCH" | "DELETE";

export class Api {
  constructor(
    private readonly palogging: Palogging,
    private readonly base = "",
    private readonly hent: typeof fetch = (...a) => fetch(...a),
  ) {}

  private async svar(metode: Metode, sti: string, innhold?: unknown): Promise<Response> {
    const token = await this.palogging.hentToken(false);
    let svar: Response;
    try {
      svar = await this.hent(`${this.base}/api/v1${sti}`, {
        method: metode,
        headers: {
          Authorization: `Bearer ${token}`,
          ...(innhold === undefined ? {} : { "Content-Type": "application/json" }),
        },
        ...(innhold === undefined ? {} : { body: JSON.stringify(innhold) }),
        cache: "no-store",
      });
    } catch {
      throw new ApiFeil(0, "Får ikke kontakt med Datasheet-tjenesten.");
    }
    if (svar.ok) return svar;
    let kropp: unknown = null;
    try {
      kropp = await svar.json();
    } catch {
      // ikke JSON
    }
    if (svar.status === 401) this.palogging.glem();
    throw new ApiFeil(svar.status, feiltekst(svar.status, kropp));
  }

  async kall<T>(metode: Metode, sti: string, innhold?: unknown): Promise<T> {
    const s = await this.svar(metode, sti, innhold);
    return (s.status === 204 ? null : await s.json()) as T;
  }

  get<T>(sti: string): Promise<T> {
    return this.kall<T>("GET", sti);
  }

  post<T>(sti: string, innhold: unknown = {}): Promise<T> {
    return this.kall<T>("POST", sti, innhold);
  }

  /** Henter en fil (CSV) med tokenet og gir den med filnavnet fra serveren. */
  async fil(sti: string): Promise<{ navn: string; data: Blob }> {
    const s = await this.svar("GET", sti);
    const cd = s.headers.get("Content-Disposition") ?? "";
    const navn = /filename="([^"]+)"/.exec(cd)?.[1] ?? "eksport.csv";
    return { navn, data: await s.blob() };
  }
}

/** Spørrestreng uten tomme verdier. */
export function sporrestreng(filter: Record<string, string | number | boolean | null | undefined>): string {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(filter)) {
    if (v === null || v === undefined || v === "") continue;
    p.set(k, String(v));
  }
  const s = p.toString();
  return s ? `?${s}` : "";
}
