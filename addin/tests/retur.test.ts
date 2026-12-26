import { describe, expect, it } from "vitest";
import { erInnloggingsretur, fullforInnloggingsretur } from "../src/palogging/retur";

describe("retur fra innloggingen", () => {
  it("kjenner igjen retur med code eller error og state", () => {
    expect(erInnloggingsretur({ hash: "#code=a&state=b" })).toBe(true);
    expect(erInnloggingsretur({ hash: "#error=access_denied&state=b" })).toBe(true);
    expect(erInnloggingsretur({ hash: "#/logg" })).toBe(false);
    expect(erInnloggingsretur({ hash: "" })).toBe(false);
    expect(erInnloggingsretur({ hash: "#code=a" })).toBe(false);
    expect(erInnloggingsretur({ hash: "#state=b" })).toBe(false);
  });

  it("kringkaster svaret én gang", async () => {
    let kall = 0;
    const feil: string[] = [];
    await fullforInnloggingsretur(
      () =>
        Promise.resolve({
          broadcastResponseToMainFrame: () => {
            kall++;
            return Promise.resolve();
          },
        }),
      (tekst) => {
        feil.push(tekst);
      },
    );
    expect(kall).toBe(1);
    expect(feil).toEqual([]);
  });

  it("viser fast norsk tekst uten den opprinnelige feilmeldingen og kaster ingenting", async () => {
    const tekster: string[] = [];
    const visFeil = (tekst: string): void => {
      tekster.push(tekst);
    };
    await expect(
      fullforInnloggingsretur(
        () =>
          Promise.resolve({
            broadcastResponseToMainFrame: () => Promise.reject(new Error("hemmelig intern feil")),
          }),
        visFeil,
      ),
    ).resolves.toBeUndefined();
    expect(tekster).toHaveLength(1);
    expect(tekster[0]).toContain("Innloggingen kunne ikke fullføres");
    expect(tekster[0]).not.toContain("hemmelig intern feil");
  });

  it("viser samme tekst når modulen ikke kan lastes", async () => {
    const tekster: string[] = [];
    const visFeil = (tekst: string): void => {
      tekster.push(tekst);
    };
    await expect(
      fullforInnloggingsretur(() => Promise.reject(new Error("fant ikke modulen")), visFeil),
    ).resolves.toBeUndefined();
    expect(tekster).toHaveLength(1);
    expect(tekster[0]).not.toContain("fant ikke modulen");
  });
});
