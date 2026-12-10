// PKCE (RFC 7636) og tilfeldige verdier med Web Crypto.

export function base64url(bytes: Uint8Array): string {
  let s = "";
  for (const b of bytes) s += String.fromCharCode(b);
  return btoa(s).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

export function tilfeldig(lengde = 32): string {
  return base64url(crypto.getRandomValues(new Uint8Array(lengde)));
}

export async function utfordring(verifikator: string): Promise<string> {
  const hash = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(verifikator));
  return base64url(new Uint8Array(hash));
}

/** Gyldig state eller code_challenge: base64url, 32–128 tegn. */
export const GYLDIG_PKCE_VERDI = /^[A-Za-z0-9_-]{32,128}$/;
