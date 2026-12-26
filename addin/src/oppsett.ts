// Oppsettet tillegget leser når det starter: /oppsett.json fra samme server (addin-web). Hver kunde
// har sitt eget, laget av addin-web ved oppstart fra miljøvariabler. Ingen adresser i koden.

export interface KeycloakOppsett {
  /** Utstederen, f.eks. http://localhost:8080/realms/datasheet. */
  utsteder: string;
  klientId: string;
  scope: string;
}

export interface EntraOppsett {
  /** Appregistreringen for tillegget. */
  klientId: string;
  /** https://login.microsoftonline.com/<tenant-id> */
  autoritet: string;
  /** Scopet til API-et, f.eks. api://<api-klient-id>/Datasheet.Kjor */
  apiScope: string;
}

export interface Oppsett {
  /** Adressen til API-et, uten / til slutt, f.eks. https://datasheet.kunde.no */
  api: string;
  palogging: "keycloak" | "entra" | "demo";
  keycloak?: KeycloakOppsett;
  entra?: EntraOppsett;
  /** Høyst så mange nøkler per kall til /berik. Flere deles i flere kall. */
  maksNoklerPerKall: number;
}

export class OppsettFeil extends Error {}

function tekst(verdi: unknown, navn: string): string {
  if (typeof verdi !== "string" || !verdi.trim()) throw new OppsettFeil(`${navn} mangler i oppsettet`);
  return verdi.trim();
}

function adresse(verdi: unknown, navn: string): string {
  const t = tekst(verdi, navn).replace(/\/+$/, "");
  let url: URL;
  try {
    url = new URL(t);
  } catch {
    throw new OppsettFeil(`${navn} er ikke en gyldig adresse`);
  }
  if (url.protocol !== "https:" && url.hostname !== "localhost") {
    throw new OppsettFeil(`${navn} må bruke https`);
  }
  return t;
}

/** Sjekker oppsettet. Kaster `OppsettFeil` med en norsk melding. */
export function tolkOppsett(raa: unknown): Oppsett {
  if (typeof raa !== "object" || raa === null) throw new OppsettFeil("oppsettet er ikke et objekt");
  const o = raa as Record<string, unknown>;
  const palogging = o.palogging;
  if (palogging !== "keycloak" && palogging !== "entra" && palogging !== "demo") {
    throw new OppsettFeil("palogging må være keycloak, entra eller demo");
  }
  const maks = o.maksNoklerPerKall ?? 5000;
  if (typeof maks !== "number" || !Number.isInteger(maks) || maks < 1) {
    throw new OppsettFeil("maksNoklerPerKall må være et positivt heltall");
  }
  const oppsett: Oppsett = { api: adresse(o.api, "api"), palogging, maksNoklerPerKall: maks };
  if (palogging === "demo") {
    return oppsett;
  }
  if (palogging === "keycloak") {
    const k = (o.keycloak ?? {}) as Record<string, unknown>;
    oppsett.keycloak = {
      utsteder: adresse(k.utsteder, "keycloak.utsteder"),
      klientId: tekst(k.klientId, "keycloak.klientId"),
      scope: typeof k.scope === "string" && k.scope.trim() ? k.scope.trim() : "openid",
    };
  } else {
    const e = (o.entra ?? {}) as Record<string, unknown>;
    oppsett.entra = {
      klientId: tekst(e.klientId, "entra.klientId"),
      autoritet: adresse(e.autoritet, "entra.autoritet"),
      apiScope: tekst(e.apiScope, "entra.apiScope"),
    };
  }
  return oppsett;
}

export async function hentOppsett(): Promise<Oppsett> {
  const svar = await fetch("oppsett.json", { cache: "no-store" });
  if (!svar.ok) throw new OppsettFeil(`fant ikke oppsett.json (${svar.status})`);
  return tolkOppsett(await svar.json());
}
