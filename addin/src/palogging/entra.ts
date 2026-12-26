// Pålogging med Entra ID og Nested App Authentication (NAA): Excel gir tillegget et token for
// brukeren som allerede er logget inn i Office (single sign-on, B3). MSAL faller tilbake til vanlig
// sprettoppvindu der Office ikke støtter NAA. Hvis den nestbare klienten feiler med en feil som ikke
// er en kjent avbrudds-/nettverksfeil, eller et interaksjonskrav først dukker opp i sprettoppvinduet
// til den nestbare klienten, bytter tillegget én gang til en vanlig MSAL-klient og prøver på nytt:
// stille først, deretter sprettoppvindu hvis brukeren ba om interaksjon. Byttet varer resten av
// økten, og kall som er i gang samtidig, fortsetter mot den vanlige klienten. Selve feilen, meldingen,
// brukernavn og token logges aldri, bare navn, errorCode, subError og eventuelt AADSTS-nummer.
//
// Kan ikke prøves uten en Entra-tenant og ekte Excel; enhetstestet med en falsk MSAL-klient.
// Oppsettet i Entra står i docs/fremdrift.md, «Det Alex må gjøre».
import type { AccountInfo, AuthenticationResult, Configuration, IPublicClientApplication } from "@azure/msal-browser";
import type { EntraOppsett } from "../oppsett";
import { IkkeInnlogget, navnFraToken, type Palogging } from "./flate";
import { AvbruttInnlogging } from "./vindu";

/** Den delen av MSAL tillegget bruker. */
export type MsalKlient = Pick<
  IPublicClientApplication,
  "acquireTokenSilent" | "acquireTokenPopup" | "getActiveAccount" | "setActiveAccount" | "getAllAccounts"
>;

export type LagMsalKlient = (konfig: Configuration) => Promise<MsalKlient>;

/** Det som er trygt å logge om en feil. */
export interface FeilDetaljer {
  navn?: string;
  errorCode?: string;
  subError?: string;
  aadsts?: string;
}

export type Logg = (tekst: string, detaljer: FeilDetaljer) => void;

/** Den ekte fabrikken: MSAL lastes bare når Entra brukes. */
export const lagNestbarKlient: LagMsalKlient = async (konfig) => {
  const msal = await import("@azure/msal-browser");
  return msal.createNestablePublicClientApplication(konfig);
};

/** Vanlig MSAL-klient for nettleseren når Office ikke kan gi token (NAA). */
export const lagVanligKlient: LagMsalKlient = async (konfig) => {
  const msal = await import("@azure/msal-browser");
  return msal.createStandardPublicClientApplication(konfig);
};

function feilKode(e: unknown): string | null {
  if (typeof e !== "object" || e === null) return null;
  const kode = (e as { errorCode?: unknown }).errorCode;
  return typeof kode === "string" && kode !== "" ? kode : null;
}

function feilNavn(e: unknown): string | null {
  if (typeof e !== "object" || e === null) return null;
  const navn = (e as { name?: unknown }).name;
  return typeof navn === "string" ? navn : null;
}

function kreverInteraksjon(e: unknown, kode: string): boolean {
  return (
    feilNavn(e) === "InteractionRequiredAuthError" ||
    kode === "interaction_required" ||
    kode === "login_required" ||
    kode === "consent_required" ||
    kode === "no_account_error" ||
    kode === "no_tokens_found"
  );
}

function feilDetaljer(e: unknown): FeilDetaljer {
  const detaljer: FeilDetaljer = {};
  if (typeof e !== "object" || e === null) return detaljer;
  const feil = e as { name?: unknown; errorCode?: unknown; subError?: unknown; message?: unknown };
  if (typeof feil.name === "string") detaljer.navn = feil.name;
  if (typeof feil.errorCode === "string") detaljer.errorCode = feil.errorCode;
  if (typeof feil.subError === "string") detaljer.subError = feil.subError;
  if (typeof feil.message === "string") {
    const aadsts = /AADSTS\d+/.exec(feil.message)?.[0];
    if (aadsts) detaljer.aadsts = aadsts;
  }
  return detaljer;
}

type Sted = "stille" | "popup";

type Utfall =
  | { slag: "interaksjon" }
  | { slag: "bytt" }
  | { slag: "avbrutt" }
  | { slag: "vindu" }
  | { slag: "kast"; feil: unknown };

function klassifiser(e: unknown, sted: Sted): Utfall {
  const kode = feilKode(e);
  if (!kode) return { slag: "kast", feil: e };
  if (kode === "user_cancelled" || kode === "user_canceled" || kode === "interaction_in_progress_cancelled") {
    return { slag: "avbrutt" };
  }
  if (kode === "popup_window_error" || kode === "empty_window_error") {
    return { slag: "vindu" };
  }
  if (
    kode === "no_network_connectivity" ||
    kode === "network_error" ||
    kode === "interaction_in_progress" ||
    kode === "block_nested_popups"
  ) {
    return { slag: "kast", feil: e };
  }
  if (kode === "timed_out") {
    return sted === "stille" ? { slag: "interaksjon" } : { slag: "kast", feil: e };
  }
  if (kreverInteraksjon(e, kode)) return { slag: "interaksjon" };
  return { slag: "bytt" };
}

const POPUP_BRO_TIMEOUT_MS = 600000;

export class EntraPalogging implements Palogging {
  readonly type = "entra";
  private klient: Promise<MsalKlient> | null = null;
  private vanligKlient: Promise<MsalKlient> | null = null;
  private byttet = false;
  private token: string | null = null;

  constructor(
    private readonly oppsett: EntraOppsett,
    private readonly lagKlient: LagMsalKlient = lagNestbarKlient,
    private readonly lagVanlig: LagMsalKlient = lagVanligKlient,
    private readonly logg: Logg = (...a) => {
      console.error(...a);
    },
  ) {}

  private konfig(): Configuration {
    return {
      auth: { clientId: this.oppsett.klientId, authority: this.oppsett.autoritet },
      cache: { cacheLocation: "sessionStorage" },
      system: { popupBridgeTimeout: POPUP_BRO_TIMEOUT_MS },
    };
  }

  private msal(vanlig: boolean): Promise<MsalKlient> {
    if (vanlig) {
      this.vanligKlient ??= this.lagVanlig(this.konfig());
      return this.vanligKlient;
    }
    this.klient ??= this.lagKlient(this.konfig());
    return this.klient;
  }

  bruker(): string | null {
    return this.token ? navnFraToken(this.token) : null;
  }

  glem(): void {
    this.token = null;
  }

  async hentToken(interaktiv: boolean): Promise<string> {
    return this.hentMed(interaktiv, this.byttet);
  }

  private async hentMed(interaktiv: boolean, vanlig: boolean): Promise<string> {
    if (!vanlig && this.byttet) return this.hentMed(interaktiv, true);
    const msal = await this.msal(vanlig);
    if (!vanlig && this.byttet) return this.hentMed(interaktiv, true);
    const scopes = [this.oppsett.apiScope];
    const konto: AccountInfo | null = msal.getActiveAccount() ?? msal.getAllAccounts()[0] ?? null;
    let svar: AuthenticationResult;
    try {
      // Med NAA finner Excel brukeren selv; kontoen trengs ikke første gang.
      svar = await msal.acquireTokenSilent(konto ? { scopes, account: konto } : { scopes });
    } catch (e) {
      if (!vanlig && this.byttet) return this.hentMed(interaktiv, true);
      const utfall = klassifiser(e, "stille");
      if (utfall.slag !== "interaksjon") {
        return this.handterFeil(e, utfall, interaktiv, vanlig);
      }
      if (!interaktiv) throw new IkkeInnlogget();
      return this.provPopup(msal, scopes, interaktiv, vanlig);
    }
    return this.fullfor(msal, svar);
  }

  private async provPopup(
    msal: MsalKlient,
    scopes: string[],
    interaktiv: boolean,
    vanlig: boolean,
  ): Promise<string> {
    let svar: AuthenticationResult;
    try {
      svar = await msal.acquireTokenPopup({ scopes, overrideInteractionInProgress: true });
    } catch (e) {
      const utfall = klassifiser(e, "popup");
      if (!vanlig && utfall.slag === "interaksjon") {
        return this.bytt(e, interaktiv);
      }
      return this.handterFeil(e, utfall, interaktiv, vanlig);
    }
    return this.fullfor(msal, svar);
  }

  private async handterFeil(
    feil: unknown,
    utfall: Utfall,
    interaktiv: boolean,
    vanlig: boolean,
  ): Promise<string> {
    switch (utfall.slag) {
      case "avbrutt":
        throw new AvbruttInnlogging();
      case "vindu":
        throw new IkkeInnlogget("Innloggingsvinduet ble stoppet. Tillat sprettoppvinduer for denne siden og prøv igjen.");
      case "kast":
        this.loggUventet(feil);
        throw utfall.feil;
      case "interaksjon":
        this.loggUventet(feil);
        throw feil;
      case "bytt":
        if (vanlig) {
          this.loggUventet(feil);
          throw feil;
        }
        return this.bytt(feil, interaktiv);
    }
  }

  private async bytt(feil: unknown, interaktiv: boolean): Promise<string> {
    if (!this.byttet) {
      this.byttet = true;
      this.logg("Den nestbare MSAL-klienten feilet; bytter til vanlig klient.", feilDetaljer(feil));
    }
    return this.hentMed(interaktiv, true);
  }

  private loggUventet(feil: unknown): void {
    this.logg("Uventet feil fra Entra-innloggingen.", feilDetaljer(feil));
  }

  private fullfor(msal: MsalKlient, svar: AuthenticationResult): string {
    if (svar.accessToken === "") throw new IkkeInnlogget("Fikk ikke noe tilgangstoken fra Entra ID.");
    msal.setActiveAccount(svar.account);
    this.token = svar.accessToken;
    return svar.accessToken;
  }

  loggUt(): Promise<void> {
    // Med single sign-on logger brukeren ut av Office, ikke av tillegget. Vi glemmer bare tokenet.
    this.token = null;
    return Promise.resolve();
  }
}
