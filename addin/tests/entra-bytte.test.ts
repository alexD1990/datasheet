import type { AuthenticationResult, Configuration, PopupRequest, SilentRequest } from "@azure/msal-browser";
import { describe, expect, it } from "vitest";
import type { EntraOppsett } from "../src/oppsett";
import {
  EntraPalogging,
  type FeilDetaljer,
  type LagMsalKlient,
  type Logg,
  type MsalKlient,
} from "../src/palogging/entra";
import { IkkeInnlogget, navnFraToken } from "../src/palogging/flate";
import { AvbruttInnlogging } from "../src/palogging/vindu";

const jwt = (krav: Record<string, unknown>): string =>
  `x.${btoa(JSON.stringify(krav)).replace(/=+$/, "").replace(/\+/g, "-").replace(/\//g, "_")}.y`;

const ENTRA: EntraOppsett = {
  klientId: "11111111-1111-1111-1111-111111111111",
  autoritet: "https://login.microsoftonline.com/tenant",
  apiScope: "api://datasheet/Datasheet.Kjor",
};

const svar = (navn: string): AuthenticationResult =>
  ({ accessToken: jwt({ preferred_username: navn }), account: { username: navn } }) as unknown as AuthenticationResult;

function feil(kode: string, melding = "feil", ekstra: Record<string, unknown> = {}): Error {
  return Object.assign(new Error(melding), { errorCode: kode, ...ekstra });
}

interface FalskKlient {
  klient: MsalKlient;
  kall: string[];
  popupKall: PopupRequest[];
  stilleKall: SilentRequest[];
}

function falskKlient(handlinger: {
  stille?: Array<AuthenticationResult | Error>;
  popup?: Array<AuthenticationResult | Error>;
}): FalskKlient {
  const stille = handlinger.stille ?? [];
  const popup = handlinger.popup ?? [];
  let stilleNr = 0;
  let popupNr = 0;
  const kall: string[] = [];
  const popupKall: PopupRequest[] = [];
  const stilleKall: SilentRequest[] = [];
  const klient: MsalKlient = {
    acquireTokenSilent(req) {
      stilleKall.push(req);
      kall.push("stille");
      const s = stille[Math.min(stilleNr, stille.length - 1)];
      stilleNr++;
      if (!s) return Promise.reject(feil("mangler"));
      return s instanceof Error ? Promise.reject(s) : Promise.resolve(s);
    },
    acquireTokenPopup(req) {
      popupKall.push(req);
      kall.push("popup");
      const s = popup[Math.min(popupNr, popup.length - 1)];
      popupNr++;
      if (!s) return Promise.reject(feil("user_cancelled"));
      return s instanceof Error ? Promise.reject(s) : Promise.resolve(s);
    },
    getActiveAccount: () => null,
    setActiveAccount: () => undefined,
    getAllAccounts: () => [],
  };
  return { klient, kall, popupKall, stilleKall };
}

function fabrikk(klient: MsalKlient): { lag: LagMsalKlient; konfig: Configuration[] } {
  const konfig: Configuration[] = [];
  return {
    konfig,
    lag: (k) => {
      konfig.push(k);
      return Promise.resolve(klient);
    },
  };
}

function loggSamler(): { logg: Logg; kall: Array<{ tekst: string; detaljer: FeilDetaljer }> } {
  const kall: Array<{ tekst: string; detaljer: FeilDetaljer }> = [];
  return {
    kall,
    logg: (tekst, detaljer) => {
      kall.push({ tekst, detaljer });
    },
  };
}

const ingenLogg: Logg = () => undefined;

describe("bytte til vanlig MSAL-klient", () => {
  it.each(["nested_app_auth_bridge_disabled", "no_account_found", "unknown_error"])(
    "bytter én gang når stille feiler med %s",
    async (kode) => {
      const nestbar = falskKlient({ stille: [feil(kode)] });
      const vanligKlient = falskKlient({ stille: [svar("ola@kunde.no")] });
      const nestbarFabrikk = fabrikk(nestbar.klient);
      const vanligFabrikk = fabrikk(vanligKlient.klient);
      const p = new EntraPalogging(ENTRA, nestbarFabrikk.lag, vanligFabrikk.lag, ingenLogg);

      expect(navnFraToken(await p.hentToken(false))).toBe("ola@kunde.no");
      expect(nestbarFabrikk.konfig).toHaveLength(1);
      expect(vanligFabrikk.konfig).toHaveLength(1);
      expect(nestbar.kall).toEqual(["stille"]);
      expect(vanligKlient.kall).toEqual(["stille"]);

      await p.hentToken(false);
      expect(nestbarFabrikk.konfig).toHaveLength(1);
      expect(vanligFabrikk.konfig).toHaveLength(1);
      expect(vanligKlient.kall).toEqual(["stille", "stille"]);
    },
  );

  it("interaction_required og popup-feil access_denied bytter, og vanlig klient prøver stille før popup", async () => {
    const nestbar = falskKlient({
      stille: [feil("interaction_required", "x", { name: "InteractionRequiredAuthError" })],
      popup: [feil("access_denied")],
    });
    const vanlig = falskKlient({
      stille: [feil("interaction_required", "x", { name: "InteractionRequiredAuthError" })],
      popup: [svar("kari@kunde.no")],
    });
    const p = new EntraPalogging(ENTRA, fabrikk(nestbar.klient).lag, fabrikk(vanlig.klient).lag, ingenLogg);

    expect(navnFraToken(await p.hentToken(true))).toBe("kari@kunde.no");
    expect(nestbar.kall).toEqual(["stille", "popup"]);
    expect(vanlig.kall).toEqual(["stille", "popup"]);
  });

  it("etter byttet gir ikke-interaktiv stille interaksjonskrav IkkeInnlogget uten popup", async () => {
    const nestbar = falskKlient({ stille: [feil("nested_app_auth_bridge_disabled")] });
    const vanlig = falskKlient({
      stille: [feil("interaction_required", "x", { name: "InteractionRequiredAuthError" })],
    });
    const logg = loggSamler();
    const p = new EntraPalogging(ENTRA, fabrikk(nestbar.klient).lag, fabrikk(vanlig.klient).lag, logg.logg);

    await expect(p.hentToken(false)).rejects.toBeInstanceOf(IkkeInnlogget);
    expect(vanlig.kall).toEqual(["stille"]);
    expect(logg.kall).toHaveLength(1);
  });

  it("interaksjonskrav fra popup hos den første klienten gir bytte til vanlig klient", async () => {
    const popupKrav = feil("interaction_required", "x", { name: "InteractionRequiredAuthError" });
    const nestbar = falskKlient({
      stille: [feil("interaction_required", "x", { name: "InteractionRequiredAuthError" })],
      popup: [popupKrav],
    });
    const vanlig = falskKlient({
      stille: [feil("interaction_required", "x", { name: "InteractionRequiredAuthError" })],
      popup: [svar("kari@kunde.no")],
    });
    const logg = loggSamler();
    const p = new EntraPalogging(ENTRA, fabrikk(nestbar.klient).lag, fabrikk(vanlig.klient).lag, logg.logg);

    expect(navnFraToken(await p.hentToken(true))).toBe("kari@kunde.no");
    expect(nestbar.kall).toEqual(["stille", "popup"]);
    expect(vanlig.kall).toEqual(["stille", "popup"]);
    expect(logg.kall).toHaveLength(1);
    expect(logg.kall[0]?.tekst).toContain("bytter");
    expect(logg.kall[0]?.detaljer.errorCode).toBe("interaction_required");
  });

  it("interaksjonskrav fra popup hos den vanlige klienten kastes videre uten nytt bytte", async () => {
    const krav = feil("interaction_required", "x", { name: "InteractionRequiredAuthError" });
    const nestbar = falskKlient({
      stille: [feil("interaction_required", "x", { name: "InteractionRequiredAuthError" })],
      popup: [feil("access_denied")],
    });
    const vanlig = falskKlient({
      stille: [feil("interaction_required", "x", { name: "InteractionRequiredAuthError" })],
      popup: [krav],
    });
    let vanligKalt = 0;
    const p = new EntraPalogging(ENTRA, fabrikk(nestbar.klient).lag, () => {
      vanligKalt++;
      return Promise.resolve(vanlig.klient);
    }, ingenLogg);

    await expect(p.hentToken(true)).rejects.toBe(krav);
    expect(vanligKalt).toBe(1);
    expect(vanlig.kall).toEqual(["stille", "popup"]);
  });

  it("samtidige kall under byttet fortsetter med den vanlige klienten og logger byttet bare én gang", async () => {
    const nestbar = falskKlient({
      stille: [feil("unknown_error"), feil("unknown_error")],
    });
    const vanlig = falskKlient({
      stille: [svar("ola@kunde.no"), svar("kari@kunde.no")],
    });
    const logg = loggSamler();
    const p = new EntraPalogging(ENTRA, fabrikk(nestbar.klient).lag, fabrikk(vanlig.klient).lag, logg.logg);

    const [forst, andre] = await Promise.all([p.hentToken(false), p.hentToken(false)]);
    expect([navnFraToken(forst), navnFraToken(andre)].sort()).toEqual(["kari@kunde.no", "ola@kunde.no"]);
    expect(nestbar.kall).toEqual(["stille", "stille"]);
    expect(vanlig.kall).toEqual(["stille", "stille"]);
    expect(logg.kall).toHaveLength(1);
    expect(logg.kall[0]?.tekst).toContain("bytter");
    expect(logg.kall[0]?.detaljer.errorCode).toBe("unknown_error");
  });

  it("feiler den vanlige klienten også, kastes dens feil videre", async () => {
    const vanligFeil = feil("server_error", "serverfeil");
    const nestbar = falskKlient({ stille: [feil("unknown_error")] });
    const vanlig = falskKlient({ stille: [vanligFeil] });
    const p = new EntraPalogging(ENTRA, fabrikk(nestbar.klient).lag, fabrikk(vanlig.klient).lag, ingenLogg);

    await expect(p.hentToken(false)).rejects.toBe(vanligFeil);
  });

  it("feil uten errorCode gir aldri bytte og kastes uendret", async () => {
    const original = new Error("uten kode");
    const nestbar = falskKlient({ stille: [original] });
    let vanligKalt = 0;
    const vanlig: LagMsalKlient = () => {
      vanligKalt++;
      return Promise.resolve(falskKlient({ stille: [svar("x")] }).klient);
    };
    const p = new EntraPalogging(ENTRA, fabrikk(nestbar.klient).lag, vanlig, ingenLogg);

    await expect(p.hentToken(true)).rejects.toBe(original);
    expect(vanligKalt).toBe(0);
  });
});

describe("ingen bytte ved kjente feil", () => {
  it.each(["user_cancelled", "user_canceled", "interaction_in_progress_cancelled"])(
    "avbrudd %s fra popup gir AvbruttInnlogging uten bytte",
    async (kode) => {
      const nestbar = falskKlient({
        stille: [feil("interaction_required", "x", { name: "InteractionRequiredAuthError" })],
        popup: [feil(kode)],
      });
      let vanligKalt = 0;
      const logg = loggSamler();
      const p = new EntraPalogging(
        ENTRA,
        fabrikk(nestbar.klient).lag,
        () => {
          vanligKalt++;
          return Promise.resolve(falskKlient({ stille: [svar("x")] }).klient);
        },
        logg.logg,
      );

      await expect(p.hentToken(true)).rejects.toBeInstanceOf(AvbruttInnlogging);
      expect(vanligKalt).toBe(0);
      expect(logg.kall).toEqual([]);
    },
  );

  it.each(["popup_window_error", "empty_window_error"])(
    "vindusfeil %s gir IkkeInnlogget med norsk tekst uten bytte",
    async (kode) => {
      const nestbar = falskKlient({
        stille: [feil("interaction_required", "x", { name: "InteractionRequiredAuthError" })],
        popup: [feil(kode)],
      });
      let vanligKalt = 0;
      const p = new EntraPalogging(ENTRA, fabrikk(nestbar.klient).lag, () => {
        vanligKalt++;
        return Promise.resolve(falskKlient({ stille: [svar("x")] }).klient);
      }, ingenLogg);

      await expect(p.hentToken(true)).rejects.toThrow(/innloggingsvindu.*stoppet/i);
      await expect(p.hentToken(true)).rejects.toBeInstanceOf(IkkeInnlogget);
      expect(vanligKalt).toBe(0);
    },
  );

  it.each(["no_network_connectivity", "network_error", "interaction_in_progress", "block_nested_popups"])(
    "stille feil %s kastes uendret uten bytte",
    async (kode) => {
      const original = feil(kode);
      const nestbar = falskKlient({ stille: [original] });
      let vanligKalt = 0;
      const p = new EntraPalogging(ENTRA, fabrikk(nestbar.klient).lag, () => {
        vanligKalt++;
        return Promise.resolve(falskKlient({ stille: [svar("x")] }).klient);
      }, ingenLogg);

      await expect(p.hentToken(true)).rejects.toBe(original);
      expect(vanligKalt).toBe(0);
    },
  );

  it("timed_out fra popup kastes uendret uten bytte", async () => {
    const original = feil("timed_out");
    const nestbar = falskKlient({
      stille: [feil("interaction_required", "x", { name: "InteractionRequiredAuthError" })],
      popup: [original],
    });
    let vanligKalt = 0;
    const p = new EntraPalogging(ENTRA, fabrikk(nestbar.klient).lag, () => {
      vanligKalt++;
      return Promise.resolve(falskKlient({ stille: [svar("x")] }).klient);
    }, ingenLogg);

    await expect(p.hentToken(true)).rejects.toBe(original);
    expect(vanligKalt).toBe(0);
  });

  it("timed_out fra acquireTokenSilent regnes som interaksjonskrav", async () => {
    const ikkeInteraktiv = falskKlient({ stille: [feil("timed_out")] });
    const vanligKalt: number[] = [];
    const p1 = new EntraPalogging(
      ENTRA,
      fabrikk(ikkeInteraktiv.klient).lag,
      () => {
        vanligKalt.push(1);
        return Promise.resolve(falskKlient({ stille: [svar("x")] }).klient);
      },
      ingenLogg,
    );
    await expect(p1.hentToken(false)).rejects.toBeInstanceOf(IkkeInnlogget);
    expect(vanligKalt).toEqual([]);
    expect(ikkeInteraktiv.kall).toEqual(["stille"]);

    const interaktiv = falskKlient({
      stille: [feil("timed_out")],
      popup: [svar("kari@kunde.no")],
    });
    const p2 = new EntraPalogging(
      ENTRA,
      fabrikk(interaktiv.klient).lag,
      () => {
        vanligKalt.push(1);
        return Promise.resolve(falskKlient({ stille: [svar("x")] }).klient);
      },
      ingenLogg,
    );
    expect(navnFraToken(await p2.hentToken(true))).toBe("kari@kunde.no");
    expect(vanligKalt).toEqual([]);
    expect(interaktiv.kall).toEqual(["stille", "popup"]);
  });
});

describe("oppsett og logging", () => {
  it("begge klientene har popupBridgeTimeout og popup har overrideInteractionInProgress", async () => {
    const nestbar = falskKlient({
      stille: [feil("interaction_required", "x", { name: "InteractionRequiredAuthError" })],
      popup: [feil("access_denied")],
    });
    const vanlig = falskKlient({
      stille: [feil("interaction_required", "x", { name: "InteractionRequiredAuthError" })],
      popup: [svar("kari@kunde.no")],
    });
    const nestbarFabrikk = fabrikk(nestbar.klient);
    const vanligFabrikk = fabrikk(vanlig.klient);
    const p = new EntraPalogging(ENTRA, nestbarFabrikk.lag, vanligFabrikk.lag, ingenLogg);

    expect(navnFraToken(await p.hentToken(true))).toBe("kari@kunde.no");
    expect(nestbarFabrikk.konfig[0]?.system?.popupBridgeTimeout).toBe(600000);
    expect(vanligFabrikk.konfig[0]?.system?.popupBridgeTimeout).toBe(600000);

    expect(nestbar.popupKall).toHaveLength(1);
    expect(nestbar.popupKall[0]?.overrideInteractionInProgress).toBe(true);
    expect(vanlig.popupKall).toHaveLength(1);
    expect(vanlig.popupKall[0]?.overrideInteractionInProgress).toBe(true);
  });

  it("logger bare trygge detaljer, aldri feilen, meldingen eller brukernavn", async () => {
    const nestbarFeil = feil("unknown_error", "AADSTS50020 for ola@privat.no med token abc", {
      name: "ServerError",
      subError: "detalj",
    });
    const vanligFeil = feil("server_error", "Mer AADSTS50020 om ola@privat.no", {
      name: "ServerError",
    });
    const nestbar = falskKlient({ stille: [nestbarFeil] });
    const vanlig = falskKlient({ stille: [vanligFeil] });
    const logg = loggSamler();
    const p = new EntraPalogging(ENTRA, fabrikk(nestbar.klient).lag, fabrikk(vanlig.klient).lag, logg.logg);

    await expect(p.hentToken(false)).rejects.toBe(vanligFeil);
    expect(logg.kall).toHaveLength(2);
    expect(logg.kall[0]?.detaljer).toEqual({
      navn: "ServerError",
      errorCode: "unknown_error",
      subError: "detalj",
      aadsts: "AADSTS50020",
    });
    expect(logg.kall[1]?.detaljer).toEqual({
      navn: "ServerError",
      errorCode: "server_error",
      aadsts: "AADSTS50020",
    });
    const alt = JSON.stringify(logg.kall);
    expect(alt).not.toContain("ola@privat.no");
    expect(alt).not.toContain("Mer AADSTS");
    expect(alt).not.toContain("token abc");
    expect(logg.kall.every((k) => Object.keys(k.detaljer).every((n) => ["navn", "errorCode", "subError", "aadsts"].includes(n)))).toBe(true);
  });

  it("logger ikke IkkeInnlogget ved vanlig oppstart eller avbrudd", async () => {
    const logg = loggSamler();
    const ikkeInteraktiv = falskKlient({
      stille: [feil("interaction_required", "x", { name: "InteractionRequiredAuthError" })],
    });
    const p1 = new EntraPalogging(ENTRA, fabrikk(ikkeInteraktiv.klient).lag, fabrikk(ikkeInteraktiv.klient).lag, logg.logg);
    await expect(p1.hentToken(false)).rejects.toBeInstanceOf(IkkeInnlogget);

    const avbrutt = falskKlient({
      stille: [feil("interaction_required", "x", { name: "InteractionRequiredAuthError" })],
      popup: [feil("user_canceled")],
    });
    const p2 = new EntraPalogging(ENTRA, fabrikk(avbrutt.klient).lag, fabrikk(avbrutt.klient).lag, logg.logg);
    await expect(p2.hentToken(true)).rejects.toBeInstanceOf(AvbruttInnlogging);
    expect(logg.kall).toEqual([]);
  });
});
