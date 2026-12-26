// Klienten for Datasheet API (/api/v1/). Tokenet kommer fra påloggingen; ved 401 glemmes det.
import type { Celleverdi } from "./excel/flate";
import type { Palogging } from "./palogging/flate";
import type { ParameterDef } from "./skjema";

export interface KatalogOppforing {
  id: number;
  navn: string;
  beskrivelse: string;
  domene: string | null;
  versjon: number;
  inn_nokkeltype: string | null;
  dataklasse: string;
  krever_formaal: boolean;
  maks_rader: number;
  parametere: ParameterDef[];
  kolonner?: string[];
}

export interface Kjoring {
  kjoring_id: string;
  kolonner: string[];
  rader: Celleverdi[][];
  avkortet: boolean;
  antall_rader: number;
  ugyldige_nokler: { verdi: string; grunn: string }[] | null;
  /** `tekst`, `tall`, `dato`, `tidspunkt` eller `boolsk` per kolonne. Mangler hos eldre API-er. */
  kolonnetyper?: string[];
}

/** En feil fra API-et eller nettet. `status` er 0 når API-et ikke kunne nås. */
export class ApiFeil extends Error {
  constructor(
    readonly status: number,
    readonly detalj: string | null,
    readonly kjoringId: string | null = null,
  ) {
    super(detalj ?? `HTTP ${status}`);
  }
}

export class ApiKlient {
  constructor(
    private readonly base: string,
    private readonly palogging: Palogging,
    private readonly hent: typeof fetch = (...a) => fetch(...a),
  ) {}

  katalog(nokkeltype?: string): Promise<KatalogOppforing[]> {
    const q = nokkeltype ? `?nokkeltype=${encodeURIComponent(nokkeltype)}` : "";
    return this.kall<KatalogOppforing[]>("GET", `/api/v1/katalog${q}`);
  }

  katalogOppforing(id: number): Promise<KatalogOppforing> {
    return this.kall<KatalogOppforing>("GET", `/api/v1/katalog/${id}`);
  }

  kjor(id: number, parametre: Record<string, unknown>, formaal: string | null): Promise<Kjoring> {
    return this.kall<Kjoring>("POST", `/api/v1/kjor/${id}`, { parametre, formaal });
  }

  berik(id: number, nokler: string[], formaal: string | null, parametre: Record<string, unknown> = {}): Promise<Kjoring> {
    return this.kall<Kjoring>("POST", `/api/v1/berik/${id}`, { nokler, formaal, parametre });
  }

  private async kall<T>(metode: "GET" | "POST", sti: string, innhold?: unknown): Promise<T> {
    const token = await this.palogging.hentToken(false);
    let svar: Response;
    try {
      svar = await this.hent(`${this.base}${sti}`, {
        method: metode,
        headers: {
          Authorization: `Bearer ${token}`,
          ...(innhold === undefined ? {} : { "Content-Type": "application/json" }),
        },
        ...(innhold === undefined ? {} : { body: JSON.stringify(innhold) }),
        cache: "no-store",
      });
    } catch {
      throw new ApiFeil(0, null);
    }
    if (svar.ok) return (await svar.json()) as T;
    let detalj: string | null = null;
    let kjoringId: string | null = null;
    try {
      const j = (await svar.json()) as { detail?: unknown; kjoring_id?: unknown };
      if (typeof j.detail === "string") detalj = j.detail;
      if (typeof j.kjoring_id === "string") kjoringId = j.kjoring_id;
    } catch {
      // ikke JSON; bruk standardmeldingen
    }
    if (svar.status === 401) this.palogging.glem();
    throw new ApiFeil(svar.status, detalj, kjoringId);
  }
}
