import type { AuthenticationResult, Configuration } from "@azure/msal-browser";
import { describe, expect, it } from "vitest";
import { tolkOppsett } from "../src/oppsett";
import { EntraPalogging, type MsalKlient } from "../src/palogging/entra";
import { IkkeInnlogget, navnFraToken } from "../src/palogging/flate";
import { KeycloakPalogging } from "../src/palogging/keycloak";
import { utfordring } from "../src/palogging/pkce";

const jwt = (krav: Record<string, unknown>): string =>
  `x.${btoa(JSON.stringify(krav)).replace(/=+$/, "").replace(/\+/g, "-").replace(/\//g, "_")}.y`;

const ENTRA = { klientId: "11111111-1111-1111-1111-111111111111", autoritet: "https://login.microsoftonline.com/tenant", apiScope: "api://datasheet/Datasheet.Kjor" };

function falskMsal(oppfoersel: { stille: "ok" | "interaksjon" | "feil"; popup?: "ok" | "avbrutt" }) {
  const logg: string[] = [];
  let konfig: Configuration | null = null;
  const resultat = (navn: string): AuthenticationResult =>
    ({ accessToken: jwt({ preferred_username: navn }), account: { username: navn } }) as unknown as AuthenticationResult;
  const klient: MsalKlient = {
    acquireTokenSilent: (req) => {
      logg.push(`stille:${req.scopes.join(",")}:${req.account ? "konto" : "uten konto"}`);
      if (oppfoersel.stille === "ok") return Promise.resolve(resultat("ola@kunde.no"));
      if (oppfoersel.stille === "interaksjon") return Promise.reject(Object.assign(new Error("x"), { name: "InteractionRequiredAuthError", errorCode: "interaction_required" }));
      return Promise.reject(Object.assign(new Error("nettverk"), { errorCode: "network_error" }));
    },
    acquireTokenPopup: (req) => {
      logg.push(`popup:${req.scopes.join(",")}`);
      return oppfoersel.popup === "ok" ? Promise.resolve(resultat("kari@kunde.no")) : Promise.reject(new Error("user_cancelled"));
    },
    getActiveAccount: () => null,
    setActiveAccount: (k) => {
      logg.push(`aktiv:${k?.username ?? "ingen"}`);
    },
    getAllAccounts: () => [],
  };
  return {
    logg,
    konfig: () => konfig,
    lag: (k: Configuration) => {
      konfig = k;
      return Promise.resolve(klient);
    },
  };
}

describe("Entra med Nested App Authentication (falske svar)", () => {
  it("single sign-on uten vindu", async () => {
    const m = falskMsal({ stille: "ok" });
    const p = new EntraPalogging(ENTRA, m.lag);
    expect(navnFraToken(await p.hentToken(false))).toBe("ola@kunde.no");
    expect(p.bruker()).toBe("ola@kunde.no");
    expect(m.konfig()?.auth).toMatchObject({ clientId: ENTRA.klientId, authority: ENTRA.autoritet });
    expect(m.logg).toEqual(["stille:api://datasheet/Datasheet.Kjor:uten konto", "aktiv:ola@kunde.no"]);
  });

  it("krever interaksjon: sprettopp bare når brukeren ber om det", async () => {
    const m = falskMsal({ stille: "interaksjon", popup: "ok" });
    const p = new EntraPalogging(ENTRA, m.lag);
    await expect(p.hentToken(false)).rejects.toBeInstanceOf(IkkeInnlogget);
    expect(m.logg.some((l) => l.startsWith("popup"))).toBe(false);
    expect(navnFraToken(await p.hentToken(true))).toBe("kari@kunde.no");
    expect(m.logg).toContain("popup:api://datasheet/Datasheet.Kjor");
  });

  it("andre feil sendes videre, avbrutt sprettopp gir feil, og utlogging glemmer tokenet", async () => {
    await expect(new EntraPalogging(ENTRA, falskMsal({ stille: "feil" }).lag).hentToken(true)).rejects.toThrow("nettverk");
    await expect(new EntraPalogging(ENTRA, falskMsal({ stille: "interaksjon", popup: "avbrutt" }).lag).hentToken(true)).rejects.toThrow("user_cancelled");
    const p = new EntraPalogging(ENTRA, falskMsal({ stille: "ok" }).lag);
    await p.hentToken(false);
    await p.loggUt();
    expect(p.bruker()).toBeNull();
  });
});

describe("Keycloak med PKCE (falsk Keycloak)", () => {
  const UTSTEDER = "http://localhost:8080/realms/datasheet";
  const oppdagelse = {
    authorization_endpoint: `${UTSTEDER}/protocol/openid-connect/auth`,
    token_endpoint: `${UTSTEDER}/protocol/openid-connect/token`,
    end_session_endpoint: `${UTSTEDER}/protocol/openid-connect/logout`,
  };

  function oppsett(tokenSvar: () => Response) {
    const skjemaer: URLSearchParams[] = [];
    const hent = (url: string | URL | Request, init?: RequestInit): Promise<Response> => {
      const u = url instanceof Request ? url.url : url.toString();
      if (u.endsWith("/.well-known/openid-configuration")) return Promise.resolve(Response.json(oppdagelse));
      skjemaer.push(new URLSearchParams(init?.body as string));
      return Promise.resolve(tokenSvar());
    };
    return { skjemaer, hent };
  }

  it("autorisasjonskode med PKCE, og state må stemme", async () => {
    const { skjemaer, hent } = oppsett(() => Response.json({ access_token: jwt({ preferred_username: "saksbehandler" }), expires_in: 300, refresh_token: "r1" }));
    let startUrl = "";
    const p = new KeycloakPalogging({ utsteder: UTSTEDER, klientId: "datasheet-addin", scope: "openid" }, "http://localhost:3000/palogging.html", (url) => {
      startUrl = url;
      const state = new URL(url).searchParams.get("state") ?? "";
      return Promise.resolve(`http://localhost:3000/palogging.html?code=abc&state=${state}`);
    }, hent);
    await expect(p.hentToken(false)).rejects.toBeInstanceOf(IkkeInnlogget);
    await p.hentToken(true);
    expect(p.bruker()).toBe("saksbehandler");
    const start = new URL(startUrl);
    expect(start.pathname).toBe("/palogging.html");
    const skjema = skjemaer[0];
    expect(skjema?.get("grant_type")).toBe("authorization_code");
    expect(skjema?.get("code")).toBe("abc");
    expect(await utfordring(skjema?.get("code_verifier") ?? "")).toBe(start.searchParams.get("code_challenge"));
    // Gyldig token brukes uten nye kall.
    await p.hentToken(false);
    expect(skjemaer.length).toBe(1);
  });

  it("feil state avvises", async () => {
    const { hent } = oppsett(() => Response.json({ access_token: "x" }));
    const p = new KeycloakPalogging({ utsteder: UTSTEDER, klientId: "k", scope: "openid" }, "http://localhost:3000/palogging.html", () =>
      Promise.resolve(`http://localhost:3000/palogging.html?code=abc&state=${"x".repeat(40)}`), hent);
    await expect(p.hentToken(true)).rejects.toThrow("state");
  });

  it("fornyer med refresh-token når tokenet er utløpt", async () => {
    let na = 0;
    const { skjemaer, hent } = oppsett(() => Response.json({ access_token: jwt({ preferred_username: "sb" }), expires_in: 60, refresh_token: "r" }));
    const p = new KeycloakPalogging({ utsteder: UTSTEDER, klientId: "k", scope: "openid" }, "http://localhost:3000/palogging.html", (url) =>
      Promise.resolve(`http://x/?code=c&state=${new URL(url).searchParams.get("state") ?? ""}`), hent, () => na);
    await p.hentToken(true);
    na = 120_000;
    await p.hentToken(false);
    expect(skjemaer.map((s) => s.get("grant_type"))).toEqual(["authorization_code", "refresh_token"]);
  });

  it("oppdagelse som peker til en annen vert, avvises", async () => {
    const p = new KeycloakPalogging({ utsteder: UTSTEDER, klientId: "k", scope: "openid" }, "http://localhost:3000/palogging.html", (url) =>
      Promise.resolve(`http://x/?code=c&state=${new URL(url).searchParams.get("state") ?? ""}`), () =>
      Promise.resolve(Response.json({ ...oppdagelse, token_endpoint: "https://ondsinnet.no/token" })));
    await expect(p.hentToken(true)).rejects.toThrow("token_endpoint");
  });
});

describe("oppsettet", () => {
  it("velger pålogging og krever https utenfor localhost", () => {
    expect(tolkOppsett({ api: "https://api.kunde.no/", palogging: "entra", entra: ENTRA })).toMatchObject({ api: "https://api.kunde.no", maksNoklerPerKall: 5000 });
    expect(() => tolkOppsett({ api: "http://api.kunde.no", palogging: "entra", entra: ENTRA })).toThrow("https");
    expect(() => tolkOppsett({ api: "http://localhost:8000", palogging: "ldap" })).toThrow("palogging");
    expect(() => tolkOppsett({ api: "http://localhost:8000", palogging: "keycloak", keycloak: {} })).toThrow("utsteder");
  });
});
