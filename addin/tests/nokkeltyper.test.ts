import { describe, expect, it } from "vitest";
import { analyser } from "../src/berik";
import { normaliserFnr, normaliserKontonr, normaliserOrgnr, proev } from "../src/nokkeltyper";
import { lagFnr, lagKontonr, lagOrgnr } from "./hjelp";

const fnr = lagFnr(1, 1, 1990);
const fnr2 = lagFnr(15, 6, 1985);
const orgnr = lagOrgnr(91234567);
const kontonr = lagKontonr(1234567890);

describe("normalisering (samme regler som API-et)", () => {
  it("godtar vanlige skrivemåter fra Excel", () => {
    expect(normaliserFnr(`${fnr.slice(0, 6)} ${fnr.slice(6)}`)).toBe(fnr);
    expect(normaliserOrgnr(`NO ${orgnr.slice(0, 3)} ${orgnr.slice(3, 6)} ${orgnr.slice(6)} MVA`)).toBe(orgnr);
    expect(normaliserKontonr(`${kontonr.slice(0, 4)}.${kontonr.slice(4, 6)}.${kontonr.slice(6)}`)).toBe(kontonr);
  });

  it("legger på ledende null som Excel har fjernet", () => {
    const medNull = lagFnr(1, 2, 1990);
    expect(medNull.startsWith("0")).toBe(true);
    expect(normaliserFnr(Number(medNull))).toBe(medNull);
  });

  it("gir grunnen for ugyldige nøkler", () => {
    expect(proev("fnr", "12345678901")).toEqual({ grunn: "ugyldig dato" });
    expect(proev("fnr", fnr.slice(0, 10) + String((Number(fnr[10]) + 1) % 10))).toEqual({ grunn: "feil kontrollsiffer" });
    expect(proev("fnr", "abc")).toEqual({ grunn: "ikke bare sifre" });
    expect(proev("orgnr", "1234")).toEqual({ grunn: "må ha 9 sifre" });
    expect(proev("fnr", " ")).toEqual({ grunn: "tom" });
  });
});

describe("gjenkjenning av nøkkeltype i en markering", () => {
  it("finner fnr, hopper over overskrift og tomme celler", () => {
    const a = analyser(["Fødselsnummer", fnr, null, "", `${fnr2.slice(0, 6)} ${fnr2.slice(6)}`, "12345678901"]);
    expect(a.type).toBe("fnr");
    expect(a.overskrift).toBe(true);
    expect(a.antallTomme).toBe(2);
    expect(a.verdier).toEqual([fnr, `${fnr2.slice(0, 6)} ${fnr2.slice(6)}`, "12345678901"]);
    expect(a.antallUgyldige).toBe(1);
  });

  it("velger typen flest verdier er gyldige for", () => {
    expect(analyser([orgnr, lagOrgnr(81234567), fnr]).type).toBe("orgnr");
    expect(analyser([kontonr, lagKontonr(2234567890), fnr]).type).toBe("kontonr");
  });

  it("uten overskrift er første celle data", () => {
    const a = analyser([fnr, fnr2]);
    expect(a.overskrift).toBe(false);
    expect(a.verdier).toEqual([fnr, fnr2]);
  });

  it("tall fra Excel sendes som heltall", () => {
    const a = analyser([Number(orgnr)]);
    expect(a.type).toBe("orgnr");
    expect(a.verdier).toEqual([orgnr]);
  });

  it("gir ingen type når ingenting er gyldig", () => {
    const a = analyser(["Navn", "Ola", "Kari"]);
    expect(a.type).toBeNull();
  });

  it("fjerner duplikater", () => {
    expect(analyser([fnr, fnr, fnr2]).verdier).toEqual([fnr, fnr2]);
  });
});
