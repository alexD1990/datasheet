// Håndterer returen fra identitetsleverandøren når MSAL bruker sprettoppvindu eller videresending.
// MSAL v5 krever at siden svaret kommer tilbake til, kaller broadcastResponseToMainFrame, ellers
// henger innloggingen. Denne filen importerer ikke MSAL selv, slik at sjekken kan kjøres før resten
// av appen og MSAL lastes.

/** Sann når adressen ser ut som en retur fra innloggingen med både state og code eller error. */
export function erInnloggingsretur(adresse: { hash: string }): boolean {
  const parametre = new URLSearchParams(adresse.hash.replace(/^#/, ""));
  const harSvar = Boolean(parametre.get("code")) || Boolean(parametre.get("error"));
  return Boolean(parametre.get("state")) && harSvar;
}

/** Kringkaster innloggingssvaret til hovedvinduet én gang. Feil vises med en fast norsk tekst. */
export async function fullforInnloggingsretur(
  lastBro: () => Promise<{ broadcastResponseToMainFrame: () => Promise<void> }>,
  visFeil: (tekst: string) => void,
): Promise<void> {
  try {
    const bro = await lastBro();
    await bro.broadcastResponseToMainFrame();
  } catch {
    visFeil("Innloggingen kunne ikke fullføres. Lukk vinduet og prøv igjen.");
  }
}
