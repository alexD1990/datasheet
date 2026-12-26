// Grensesnittet for pålogging. To implementasjoner, valgt av oppsettet (`palogging`):
// - `KeycloakPalogging`: OIDC med autorisasjonskode og PKCE. Lokalt og i testene.
// - `EntraPalogging`: Entra ID med Nested App Authentication (MSAL). Hos kunden (B3).

export class IkkeInnlogget extends Error {
  constructor(melding = "Du er ikke logget inn.") {
    super(melding);
  }
}

export interface Palogging {
  readonly type: "keycloak" | "entra" | "demo";
  /** Gir et gyldig tilgangstoken. Med `interaktiv` åpnes innlogging om nødvendig; ellers kastes
   * `IkkeInnlogget` hvis det ikke finnes et token som kan brukes eller fornyes i det stille. */
  hentToken(interaktiv: boolean): Promise<string>;
  /** Navnet som vises, eller null hvis ingen er logget inn. */
  bruker(): string | null;
  /** Glemmer tokenet (f.eks. etter 401), så neste kall krever ny innlogging. */
  glem(): void;
  loggUt(): Promise<void>;
}

/** Leser visningsnavnet fra et JWT uten å kontrollere det (det gjør API-et). */
export function navnFraToken(token: string): string | null {
  const del = token.split(".")[1];
  if (!del) return null;
  try {
    const json = JSON.parse(atob(del.replace(/-/g, "+").replace(/_/g, "/"))) as Record<string, unknown>;
    const navn = json.preferred_username ?? json.name ?? json.upn;
    return typeof navn === "string" ? navn : null;
  } catch {
    return null;
  }
}
