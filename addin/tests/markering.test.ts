import { describe, expect, it } from "vitest";
import { FalskExcel } from "../src/excel/falsk";
import { skrivNokkelOverskrift } from "../src/excel/skriv";
import { MarkeringsVakt, Minne, SisteValg } from "../src/markering";

describe("SisteValg", () => {
  it("husker siste valg per nøkkeltype", () => {
    const v = new SisteValg();
    v.sett("orgnr", 7);
    v.sett("fnr", 3);
    expect(v.hent("orgnr", [5, 7])).toBe(7);
    expect(v.hent("fnr", [3])).toBe(3);
    v.sett("orgnr", 5);
    expect(v.hent("orgnr", [5, 7])).toBe(5);
  });

  it("gir ingenting uten valg, eller når valget ikke lenger finnes i listen", () => {
    const v = new SisteValg();
    expect(v.hent("orgnr", [5, 7])).toBeUndefined();
    v.sett("orgnr", 7);
    expect(v.hent("orgnr", [5, 6])).toBeUndefined();
    expect(v.hent("kontonr", [7])).toBeUndefined();
  });

  it("tømmes", () => {
    const v = new SisteValg();
    v.sett("orgnr", 7);
    v.tom();
    expect(v.hent("orgnr", [7])).toBeUndefined();
  });
});

describe("MarkeringsVakt", () => {
  it("sier fra når markeringen flytter seg, og bare da", async () => {
    const x = new FalskExcel();
    const vakt = new MarkeringsVakt(() => x.markeringsadresse());
    await vakt.settBasis();
    expect(await vakt.erEndret()).toBe(false);
    x.marker({ ark: "Ark1", rad: 1, kolonne: 0, rader: 3, kolonner: 1 });
    expect(await vakt.erEndret()).toBe(true);
    // Samme markering igjen er ikke en endring.
    expect(await vakt.erEndret()).toBe(false);
  });

  it("tilleggets egne skrivinger regnes ikke som at brukeren har markert noe", async () => {
    const x = new FalskExcel();
    const vakt = new MarkeringsVakt(() => x.markeringsadresse());
    await vakt.settBasis();
    // Et nytt ark flytter markeringen (som i Excel); ruten setter utgangspunktet på nytt når jobben er ferdig.
    const ark = await x.nyttArk("Svar");
    await x.aktiverArk(ark);
    await vakt.settBasis();
    expect(await vakt.erEndret()).toBe(false);
  });

  it("en feil ved lesing gir ingen endring", async () => {
    const vakt = new MarkeringsVakt(() => Promise.reject(new Error("Excel svarer ikke")));
    await vakt.settBasis();
    expect(await vakt.erEndret()).toBe(false);
  });
});

describe("Minne", () => {
  it("henter bare én gang per nøkkel i økten", async () => {
    const minne = new Minne<string[]>();
    let kall = 0;
    const last = (): Promise<string[]> => {
      kall++;
      return Promise.resolve(["a"]);
    };
    expect(await minne.hent("fnr", last)).toEqual(["a"]);
    expect(await minne.hent("fnr", last)).toEqual(["a"]);
    expect(kall).toBe(1);
    await minne.hent("orgnr", last);
    expect(kall).toBe(2);
    minne.tom();
    await minne.hent("fnr", last);
    expect(kall).toBe(3);
  });

  it("husker ikke et kall som feilet", async () => {
    const minne = new Minne<string>();
    await expect(minne.hent("fnr", () => Promise.reject(new Error("nett")))).rejects.toThrow("nett");
    await expect(minne.hent("fnr", () => Promise.resolve("ok"))).resolves.toBe("ok");
  });
});

describe("overskrift på nøkkelkolonnen (B24)", () => {
  it("skrives som tekst i en tom celle", async () => {
    const x = new FalskExcel();
    expect(await skrivNokkelOverskrift(x, "Ark1", 0, 0, "Fødselsnummer")).toBe(true);
    expect(x.finnArk("Ark1").verdi(0, 0)).toBe("Fødselsnummer");
    expect(x.finnArk("Ark1").hent(0, 0)?.format).toBe("tekst");
  });

  it("overskriver aldri en celle som har innhold", async () => {
    const x = new FalskExcel();
    x.fyll("Ark1", 0, 0, [["Mine notater"]]);
    expect(await skrivNokkelOverskrift(x, "Ark1", 0, 0, "Fødselsnummer")).toBe(false);
    expect(x.finnArk("Ark1").verdi(0, 0)).toBe("Mine notater");
  });

  it("en tom tekst skriver ingenting", async () => {
    const x = new FalskExcel();
    expect(await skrivNokkelOverskrift(x, "Ark1", 0, 0, "   ")).toBe(false);
    expect(x.finnArk("Ark1").hent(0, 0)).toBeUndefined();
  });
});
