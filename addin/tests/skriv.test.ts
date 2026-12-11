import { describe, expect, it } from "vitest";
import { iBolker, kolonnenavn, raderPerBolk, tolkAdresse } from "../src/bolker";
import { FalskExcel } from "../src/excel/falsk";
import { erstattMerknader } from "../src/excel/merknader";
import { arknavn, erNokkelkolonne, forbered, kuttVedOrd, skrivOmrade, skrivTabell, tabellnavn, tekstkolonner, tilDagnummer, unikt } from "../src/excel/skriv";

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

describe("typer i Excel", () => {
  it("nøkler er tekst, også når verdiene er tall eller kolonnen heter noe annet", () => {
    expect(erNokkelkolonne("orgnr", [923456789])).toBe(true);
    expect(erNokkelkolonne("eier_orgnr", [])).toBe(true);
    expect(erNokkelkolonne("kontonummer", [null])).toBe(true);
    expect(erNokkelkolonne("fnr", [])).toBe(true);
    expect(erNokkelkolonne("nokkel", [])).toBe(true);
    // Alle verdiene er sifre med fast lengde: kode, ikke tall.
    expect(erNokkelkolonne("postnr", ["0150", "0182", null])).toBe(true);
    // Ulik lengde, eller ekte tall (JSON), eller for kort: vanlig kolonne.
    expect(erNokkelkolonne("kode", ["12345", "123456"])).toBe(false);
    expect(erNokkelkolonne("aar", [2020, 2021])).toBe(false);
    expect(erNokkelkolonne("grad", ["1", "2"])).toBe(false);
    expect(erNokkelkolonne("navn", ["Ola", "Kari"])).toBe(false);
  });

  it("orgnr som kommer som tall, skrives som tekst (venstrejustert i Excel)", async () => {
    const f = forbered(["orgnr", "antall"], ["tall", "tall"], [[923456789, 5], [12345678, 7]]);
    expect(f.formater).toEqual(["tekst", "standard"]);
    expect(f.rader).toEqual([["923456789", 5], ["12345678", 7]]);
    const x = new FalskExcel();
    await skrivTabell(x, "Ark1", 0, 0, ["orgnr", "antall"], [[923456789, 5]], "DS_a", undefined, ["tall", "tall"]);
    expect(x.finnArk("Ark1").verdi(1, 0)).toBe("923456789");
    expect(x.finnArk("Ark1").verdi(1, 1)).toBe(5);
  });

  it("datoer blir ekte Excel-datoer med format dd.mm.åååå", async () => {
    expect(tilDagnummer("1900-03-01")).toBe(61);
    expect(tilDagnummer("2000-01-01")).toBe(36526);
    expect(tilDagnummer("2026-12-11")).toBe(46367);
    expect(tilDagnummer("ikke en dato")).toBeNull();
    const x = new FalskExcel();
    await skrivTabell(x, "Ark1", 0, 0, ["orgnr", "stiftet"], [["923456789", "2005-03-04"], ["123456789", null]], "DS_a", undefined, ["tekst", "dato"]);
    const ark = x.finnArk("Ark1");
    expect(ark.verdi(1, 1)).toBe(tilDagnummer("2005-03-04"));
    expect(typeof ark.verdi(1, 1)).toBe("number");
    expect(ark.hent(1, 1)?.format).toBe("dato");
    expect(ark.vist(1, 1)).toBe("04.03.2005");
    expect(ark.vist(2, 1)).toBe("");
    // Overskriften er fortsatt tekst.
    expect(ark.verdi(0, 1)).toBe("stiftet");
  });

  it("uten typer fra API-et faller det tilbake på tekst for kolonner med tekstverdier", () => {
    const f = forbered(["a", "b"], undefined, [["x", 1]]);
    expect(f.formater).toEqual(["tekst", "standard"]);
  });
});

describe("navn på ark", () => {
  it("kuttes ved et ordskille, ikke midt i et ord", () => {
    expect(kuttVedOrd("Virksomheter stiftet i en periode", 31)).toBe("Virksomheter stiftet i en");
    expect(arknavn("Virksomheter stiftet i en periode")).toBe("Virksomheter stiftet i en");
    expect(arknavn("Kort")).toBe("Kort");
    // Et enkelt langt ord kuttes der det må.
    expect(arknavn("x".repeat(40))).toBe("x".repeat(31));
    // Nøyaktig 31 tegn beholdes.
    expect(arknavn("a".repeat(29) + " b")).toBe("a".repeat(29) + " b");
  });

  it("er unikt, også etter kutting, og holder seg under 31 tegn", () => {
    const brukt = new Set<string>(["Virksomheter stiftet i en", "Virksomheter stiftet i en (2)"]);
    const navn = unikt("Virksomheter stiftet i en", (n) => brukt.has(n));
    expect(navn).toBe("Virksomheter stiftet i en (3)");
    const langt = "Personer i en kommune med mange ord";
    const kuttet = arknavn(langt);
    const ny = unikt(kuttet, (n) => n === kuttet);
    expect(ny.length).toBeLessThanOrEqual(31);
    expect(ny.endsWith(" (2)")).toBe(true);
    expect(ny.replace(/ \(2\)$/, "").length).toBeLessThanOrEqual(27);
    expect(langt.startsWith(ny.replace(/ \(2\)$/, ""))).toBe(true);
  });
});

describe("rad over markeringen og merknader", () => {
  it("innsetting av en rad flytter data og tabeller ned", async () => {
    const x = new FalskExcel();
    x.fyll("Ark1", 0, 0, [["a"], ["b"]]);
    const t = await x.lagTabell({ ark: "Ark1", rad: 0, kolonne: 0, rader: 2, kolonner: 1 }, "DS_t");
    await x.settInnRad("Ark1", 0);
    expect(x.finnArk("Ark1").verdi(0, 0)).toBeNull();
    expect(x.finnArk("Ark1").verdi(1, 0)).toBe("a");
    expect(x.tabeller.get(t.id)?.omrade.rad).toBe(1);
  });

  it("merknader legges på celler", async () => {
    const x = new FalskExcel();
    x.fyll("Ark1", 0, 0, [["a"]]);
    expect(await x.leggMerknader("Ark1", [{ rad: 0, kolonne: 0, tekst: "Fra «Spørring»" }])).toEqual({ lagt: 1, mangler: [] });
    expect(x.finnArk("Ark1").hent(0, 0)?.merknad).toBe("Fra «Spørring»");
    expect(x.finnArk("Ark1").verdi(0, 0)).toBe("a");
  });

  it("en merknad som ligger der fra før, erstattes, også etter at innholdet er tømt", async () => {
    const x = new FalskExcel();
    x.fyll("Ark1", 0, 0, [["navn"]]);
    await x.leggMerknader("Ark1", [{ rad: 0, kolonne: 0, tekst: "Kjørings-ID: gammel" }]);
    x.fyll("Ark1", 0, 0, [[""]]); // som Delete i Excel: innholdet går, merknaden blir
    expect(x.finnArk("Ark1").hent(0, 0)?.merknad).toBe("Kjørings-ID: gammel");
    x.fyll("Ark1", 0, 0, [["navn"]]);
    expect(await x.leggMerknader("Ark1", [{ rad: 0, kolonne: 0, tekst: "Kjørings-ID: ny" }])).toEqual({ lagt: 1, mangler: [] });
    expect(x.finnArk("Ark1").hent(0, 0)?.merknad).toBe("Kjørings-ID: ny");
  });

  it("en celle der merknaden ikke kan byttes, meldes som manglende uten å stoppe de andre", async () => {
    const x = new FalskExcel();
    x.fyll("Ark1", 0, 0, [["a", "b"]]);
    x.merknadFeil.add("0,0");
    const ut = await x.leggMerknader("Ark1", [{ rad: 0, kolonne: 0, tekst: "ny" }, { rad: 0, kolonne: 1, tekst: "ny" }]);
    expect(ut).toEqual({ lagt: 1, mangler: [{ rad: 0, kolonne: 0, tekst: "ny" }] });
    expect(x.finnArk("Ark1").hent(0, 1)?.merknad).toBe("ny");
  });

  it("erstattMerknader sletter den gamle når legging feiler etterpå", async () => {
    const lager = new Map<string, string>([["0,0", "gammel"]]);
    const ut = await erstattMerknader([{ rad: 0, kolonne: 0, tekst: "ny" }], {
      slett: (m) => {
        lager.delete(`${m.rad},${m.kolonne}`);
        return Promise.resolve();
      },
      legg: () => Promise.reject(new Error("avvist")),
    });
    expect(ut).toEqual({ lagt: 0, mangler: [{ rad: 0, kolonne: 0, tekst: "ny" }] });
    expect(lager.size).toBe(0);
  });

  it("det som limes inn rett under en tabell, blir en del av tabellen (som i Excel)", async () => {
    const x = new FalskExcel();
    const t = await skrivTabell(x, "Ark1", 0, 0, ["a"], [[1], [2]], "DS_t");
    x.fyll("Ark1", 3, 0, [[3], [4]]);
    expect(x.tabeller.get(t.id)?.omrade.rader).toBe(5);
  });
});
