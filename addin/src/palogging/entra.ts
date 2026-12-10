// Pålogging med Entra ID og Nested App Authentication (NAA): Excel gir tillegget et token for
// brukeren som allerede er logget inn i Office (single sign-on, B3). MSAL faller tilbake til vanlig
// sprettoppvindu der Office ikke støtter NAA.
//
// Kan ikke prøves uten en Entra-tenant og ekte Excel; enhetstestet med en falsk MSAL-klient.
// Oppsettet i Entra står i docs/fremdrift.md, «Det Alex må gjøre».
import type { AccountInfo, AuthenticationResult, Configuration, IPublicClientApplication } from "@azure/msal-browser";
import type { EntraOppsett } from "../oppsett";
import { IkkeInnlogget, navnFraToken, type Palogging } from "./flate";

/** Den delen av MSAL tillegget bruker. */
export type MsalKlient = Pick<
  IPublicClientApplication,
  "acquireTokenSilent" | "acquireTokenPopup" | "getActiveAccount" | "setActiveAccount" | "getAllAccounts"
>;

export type LagMsalKlient = (konfig: Configuration) => Promise<MsalKlient>;

/** Den ekte fabrikken: MSAL lastes bare når Entra brukes. */
export const lagNestbarKlient: LagMsalKlient = async (konfig) => {
  const msal = await import("@azure/msal-browser");
  return msal.createNestablePublicClientApplication(konfig);
};

function kreverInteraksjon(e: unknown): boolean {
  const navn = (e as { name?: unknown } | null)?.name;
  const kode = (e as { errorCode?: unknown } | null)?.errorCode;
  return (
    navn === "InteractionRequiredAuthError" ||
    kode === "interaction_required" ||
    kode === "login_required" ||
    kode === "consent_required" ||
    kode === "no_account_error" ||
    kode === "no_tokens_found"
  );
}

export class EntraPalogging implements Palogging {
  readonly type = "entra";
  private klient: Promise<MsalKlient> | null = null;
  private token: string | null = null;

  constructor(
    private readonly oppsett: EntraOppsett,
    private readonly lagKlient: LagMsalKlient = lagNestbarKlient,
  ) {}

  private msal(): Promise<MsalKlient> {
    this.klient ??= this.lagKlient({
      auth: { clientId: this.oppsett.klientId, authority: this.oppsett.autoritet },
      cache: { cacheLocation: "sessionStorage" },
    });
    return this.klient;
  }

  bruker(): string | null {
    return this.token ? navnFraToken(this.token) : null;
  }

  glem(): void {
    this.token = null;
  }

  async hentToken(interaktiv: boolean): Promise<string> {
    const msal = await this.msal();
    const scopes = [this.oppsett.apiScope];
    const konto: AccountInfo | null = msal.getActiveAccount() ?? msal.getAllAccounts()[0] ?? null;
    let svar: AuthenticationResult;
    try {
      // Med NAA finner Excel brukeren selv; kontoen trengs ikke første gang.
      svar = await msal.acquireTokenSilent(konto ? { scopes, account: konto } : { scopes });
    } catch (e) {
      if (!kreverInteraksjon(e)) throw e;
      if (!interaktiv) throw new IkkeInnlogget();
      svar = await msal.acquireTokenPopup({ scopes });
    }
    if (!svar.accessToken) throw new IkkeInnlogget("Fikk ikke noe tilgangstoken fra Entra ID.");
    if (svar.account) msal.setActiveAccount(svar.account);
    this.token = svar.accessToken;
    return svar.accessToken;
  }

  loggUt(): Promise<void> {
    // Med single sign-on logger brukeren ut av Office, ikke av tillegget. Vi glemmer bare tokenet.
    this.token = null;
    return Promise.resolve();
  }
}
