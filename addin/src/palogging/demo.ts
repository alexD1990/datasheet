// Stateløs 1-klikks demo-pålogging (D3): henter et kortlevd demo-token fra /api/v1/demo/token
// basert på valgt rolle i URL (?demo_rolle=...) eller sessionStorage. Brukes bare i demo-modus.
import { IkkeInnlogget, navnFraToken, type Palogging } from "./flate";

export type DemoRolle = "saksbehandler" | "analytiker" | "admin";
const LAGER_NOKKEL = "datasheet.demo.rolle";
const GYLDIGE: readonly DemoRolle[] = ["saksbehandler", "analytiker", "admin"];

function finnRolle(): DemoRolle | null {
  try {
    const param = new URLSearchParams(window.location.search).get("demo_rolle");
    if (param && (GYLDIGE as readonly string[]).includes(param)) {
      window.sessionStorage.setItem(LAGER_NOKKEL, param);
      return param as DemoRolle;
    }
    const lagret = window.sessionStorage.getItem(LAGER_NOKKEL);
    if (lagret && (GYLDIGE as readonly string[]).includes(lagret)) {
      return lagret as DemoRolle;
    }
  } catch {
    // Ingen tilgang til window/sessionStorage.
  }
  return null;
}

export class DemoPalogging implements Palogging {
  readonly type = "demo";
  private token: string | null = null;
  private rolle: DemoRolle | null = null;

  constructor(private readonly apiBase: string) {}

  bruker(): string | null {
    return this.token ? navnFraToken(this.token) : null;
  }

  glem(): void {
    this.token = null;
  }

  async hentToken(interaktiv: boolean): Promise<string> {
    if (this.token) return this.token;
    const rolle = finnRolle() ?? (interaktiv ? "saksbehandler" : null);
    if (!rolle) throw new IkkeInnlogget("Velg en demorolle på forsiden.");
    this.rolle = rolle;
    const svar = await fetch(`${this.apiBase}/api/v1/demo/token`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ rolle }),
    });
    if (!svar.ok) throw new IkkeInnlogget(`Kunne ikke hente demo-token (${svar.status})`);
    const data = (await svar.json()) as { access_token?: string };
    if (!data.access_token) throw new IkkeInnlogget("Fikk ikke noe demo-token");
    this.token = data.access_token;
    return this.token;
  }

  loggUt(): Promise<void> {
    this.token = null;
    this.rolle = null;
    try {
      window.sessionStorage.removeItem(LAGER_NOKKEL);
    } catch {
      // Ignorer.
    }
    return Promise.resolve();
  }
}
