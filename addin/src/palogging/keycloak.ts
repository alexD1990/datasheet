// Pålogging mot Keycloak (eller en annen OIDC-leverandør) med autorisasjonskode og PKCE.
// Tokens holdes bare i minnet. Fornyes i det stille med refresh-tokenet når det finnes.
import type { KeycloakOppsett } from "../oppsett";
import { IkkeInnlogget, navnFraToken, type Palogging } from "./flate";
import { tilfeldig, utfordring } from "./pkce";
import { AvbruttInnlogging, type InnloggingsVindu } from "./vindu";

interface Tokens {
  access: string;
  utloper: number;
  refresh: string | null;
}

interface Endepunkter {
  token: string;
  avslutt: string | null;
}

const SLINGRING_MS = 30_000;

export class KeycloakPalogging implements Palogging {
  readonly type = "keycloak";
  private tokens: Tokens | null = null;
  private endepunkter: Endepunkter | null = null;

  constructor(
    private readonly oppsett: KeycloakOppsett,
    private readonly tilbake: string,
    private readonly vindu: InnloggingsVindu,
    private readonly hent: typeof fetch = (...a) => fetch(...a),
    private readonly na: () => number = () => Date.now(),
  ) {}

  bruker(): string | null {
    return this.tokens ? navnFraToken(this.tokens.access) : null;
  }

  glem(): void {
    this.tokens = null;
  }

  async hentToken(interaktiv: boolean): Promise<string> {
    if (this.tokens && this.tokens.utloper - SLINGRING_MS > this.na()) return this.tokens.access;
    if (this.tokens?.refresh) {
      try {
        return await this.forny(this.tokens.refresh);
      } catch {
        this.tokens = null;
      }
    }
    if (!interaktiv) throw new IkkeInnlogget();
    return this.loggInn();
  }

  async loggUt(): Promise<void> {
    const refresh = this.tokens?.refresh;
    this.tokens = null;
    const e = this.endepunkter;
    if (refresh && e?.avslutt) {
      // Avslutter økten hos Keycloak uten å åpne et vindu.
      await this.hent(e.avslutt, {
        method: "POST",
        headers: { "Content-Type": "application/x-www-form-urlencoded" },
        body: new URLSearchParams({ client_id: this.oppsett.klientId, refresh_token: refresh }),
      }).catch(() => undefined);
    }
  }

  private async loggInn(): Promise<string> {
    const verifikator = tilfeldig(48);
    const state = tilfeldig(32);
    const challenge = await utfordring(verifikator);
    // palogging.html bygger adressen til identitetsleverandøren selv fra oppsettet, så den ikke kan
    // brukes til å sende noen videre til en annen adresse.
    const start = new URL(this.tilbake);
    start.searchParams.set("state", state);
    start.searchParams.set("code_challenge", challenge);
    const svarUrl = new URL(await this.vindu(start.toString()));
    const p = svarUrl.searchParams;
    if (p.get("error")) {
      if (p.get("error") === "access_denied") throw new AvbruttInnlogging();
      throw new Error(`Innloggingen feilet: ${p.get("error_description") ?? p.get("error") ?? ""}`);
    }
    if (p.get("state") !== state) throw new Error("Innloggingen kunne ikke bekreftes (state stemmer ikke).");
    const kode = p.get("code");
    if (!kode) throw new Error("Innloggingen ga ingen kode.");
    const e = await this.finnEndepunkter();
    return this.tokenkall(e.token, {
      grant_type: "authorization_code",
      code: kode,
      redirect_uri: this.tilbake,
      client_id: this.oppsett.klientId,
      code_verifier: verifikator,
    });
  }

  private async forny(refresh: string): Promise<string> {
    const e = await this.finnEndepunkter();
    return this.tokenkall(e.token, { grant_type: "refresh_token", refresh_token: refresh, client_id: this.oppsett.klientId });
  }

  private async tokenkall(url: string, skjema: Record<string, string>): Promise<string> {
    const svar = await this.hent(url, {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: new URLSearchParams(skjema),
    });
    if (!svar.ok) throw new IkkeInnlogget("Innloggingen ble ikke godtatt. Logg inn på nytt.");
    const j = (await svar.json()) as { access_token?: unknown; expires_in?: unknown; refresh_token?: unknown };
    if (typeof j.access_token !== "string") throw new IkkeInnlogget("Fikk ikke noe tilgangstoken.");
    const sekunder = typeof j.expires_in === "number" ? j.expires_in : 300;
    this.tokens = {
      access: j.access_token,
      utloper: this.na() + sekunder * 1000,
      refresh: typeof j.refresh_token === "string" ? j.refresh_token : null,
    };
    return j.access_token;
  }

  private async finnEndepunkter(): Promise<Endepunkter> {
    if (this.endepunkter) return this.endepunkter;
    const e = await hentEndepunkter(this.oppsett.utsteder, this.hent);
    this.endepunkter = { token: e.token, avslutt: e.avslutt };
    return this.endepunkter;
  }
}

/** Leser OIDC-oppdagelsen og sjekker at endepunktene hører til utstederen. */
export async function hentEndepunkter(
  utsteder: string,
  hent: typeof fetch = (...a) => fetch(...a),
): Promise<{ autorisasjon: string; token: string; avslutt: string | null }> {
  const svar = await hent(`${utsteder}/.well-known/openid-configuration`);
  if (!svar.ok) throw new Error(`Fant ikke innloggingstjenesten (${svar.status}).`);
  const d = (await svar.json()) as Record<string, unknown>;
  const opphav = new URL(utsteder).origin;
  const endepunkt = (navn: string): string => {
    const v = d[navn];
    if (typeof v !== "string" || new URL(v).origin !== opphav) throw new Error(`Ugyldig ${navn} fra innloggingstjenesten.`);
    return v;
  };
  return {
    autorisasjon: endepunkt("authorization_endpoint"),
    token: endepunkt("token_endpoint"),
    avslutt: typeof d.end_session_endpoint === "string" ? endepunkt("end_session_endpoint") : null,
  };
}
