import { describe, expect, it } from "vitest";
import { iBolker, kolonnenavn, raderPerBolk, tolkAdresse } from "../src/bolker";
import { FalskExcel } from "../src/excel/falsk";
import { arknavn, skrivOmrade, skrivTabell, tabellnavn, tekstkolonner } from "../src/excel/skriv";

describe("bolker", () => {
  it("holder hver bolk under grensen", () => {
    expect(raderPerBolk(7, 20_000)).toBe(2857);
    expect(raderPerBolk(50_000, 20_000)).toBe(1);
    const rader = Array.from({ length: 10 }, (_, i) => [i, i]);
    expect(iBolker(rader, 2, 6).map((b) => b.length)).toEqual([3, 3, 3, 1]);
  });

  it("adresser", () => {
    expect([kolonnenavn(0), kolonnenavn(25), kolonnenavn(26), kolonnenavn(701)]).toEqual(["A", "Z", "AA", "ZZ"]);
    expect(tolkAdresse("B2:A6")).toEqual({ rad: 1, kolonne: 0, rader: 5, kolonner: 2 });
    expect(tolkAdresse("Ark1!$C$3")).toEqual({ rad: 2, kolonne: 2, rader: 1, kolonner: 1 });
    expect(() => tolkAdresse("tull")).toThrow();
  });
});

describe("skriving til Excel", () => {
  it("store svar skrives i bolker, og alt kommer med", async () => {
    const x = new FalskExcel();
    const rader = Array.from({ length: 25_000 }, (_, i) => [`0${i}`, i, null]);
    const t = await skrivTabell(x, "Ark1", 0, 0, ["nokkel", "tall", "tom"], rader, "DS_test", 20_000);
    expect(x.skrivinger.length).toBe(4);
    expect(Math.max(...x.skrivinger)).toBeLessThanOrEqual(20_000);
    expect(x.skrivinger.reduce((s, n) => s + n, 0)).toBe(25_001 * 3);
    expect(t.omrade).toEqual({ ark: "Ark1", rad: 0, kolonne: 0, rader: 25_001, kolonner: 3 });
    const ark = x.finnArk("Ark1");
    expect(ark.verdi(25_000, 0)).toBe("024999");
    expect(ark.verdi(25_000, 1)).toBe(24_999);
  });

  it("tekstkolonner beholder ledende nuller", async () => {
    expect(tekstkolonner([["01019012345", 1, null]])).toEqual([true, false, false]);
    const x = new FalskExcel();
    await skrivOmrade(x, "Ark1", 0, 0, [["01019012345", "123"]]);
    expect(x.finnArk("Ark1").verdi(0, 0)).toBe("01019012345");
  });

  it("navn på ark og tabeller", async () => {
    expect(arknavn("Kontoer: for [orgnr]?")).toBe("Kontoer for orgnr");
    expect(arknavn("x".repeat(40)).length).toBe(31);
    const x = new FalskExcel();
    expect(await x.nyttArk("Ark1")).toBe("Ark1 (2)");
    expect(await tabellnavn(x, "Virksomheter stiftet i en periode")).toBe("DS_Virksomheter_stiftet_i_en_periode");
    await x.lagTabell({ ark: "Ark1", rad: 0, kolonne: 0, rader: 1, kolonner: 1 }, "DS_Personer_fra_fodselsnummer");
    expect(await tabellnavn(x, "Personer fra fødselsnummer")).toBe("DS_Personer_fra_fodselsnummer_2");
  });

  it("metadata ved tabellen, ikke i cellene", async () => {
    const x = new FalskExcel();
    const t = await skrivTabell(x, "Ark1", 0, 0, ["a"], [[1]], "DS_a");
    const meta = { versjon: 1 as const, sporringId: 3, sporringNavn: "a", parametre: { fra: "2000-01-01" }, formaal: "sak", kjoringId: "k", tid: "2026-12-10T10:00:00Z" };
    await x.lagreMetadata(t.id, meta);
    expect(await x.lesMetadata(t.id)).toEqual(meta);
    expect(x.finnArk("Ark1").storrelse()).toEqual({ rader: 2, kolonner: 1 });
    x.innstillinger.set(`datasheet.tabell.${t.id}`, "{ødelagt");
    expect(await x.lesMetadata(t.id)).toBeNull();
  });

  it("innsetting av kolonner flytter data og tabeller til høyre", async () => {
    const x = new FalskExcel();
    x.fyll("Ark1", 0, 0, [["a", "b"]]);
    await x.settInnKolonner("Ark1", 1, 2);
    expect(x.finnArk("Ark1").verdi(0, 3)).toBe("b");
    expect(x.finnArk("Ark1").verdi(0, 1)).toBeNull();
  });
});
