import { describe, expect, it } from "vitest";
import { delListe, validerSkjema, validerVerdi, type ParameterDef } from "../src/skjema";
import { lagFnr } from "./hjelp";

const def = (navn: string, type: string, pakrevd = true, er_liste = false): ParameterDef => ({ navn, type, pakrevd, er_liste, beskrivelse: "" });

describe("validering av én verdi", () => {
  it("dato i norsk format og ISO, også skuddår", () => {
    expect(validerVerdi("dato", "01.02.2025")).toEqual({ ok: true, verdi: "2025-02-01" });
    expect(validerVerdi("dato", "1.2.2025")).toEqual({ ok: true, verdi: "2025-02-01" });
    expect(validerVerdi("dato", "2025-02-01")).toEqual({ ok: true, verdi: "2025-02-01" });
    expect(validerVerdi("dato", "29.02.2024").ok).toBe(true);
    expect(validerVerdi("dato", "29.02.2025")).toEqual({ ok: false, feil: "er ikke en gyldig dato" });
    expect(validerVerdi("dato", "2025/02/01").ok).toBe(false);
  });

  it("tall med komma, punktum og mellomrom", () => {
    expect(validerVerdi("tall", "12,5")).toEqual({ ok: true, verdi: "12.5" });
    expect(validerVerdi("tall", "1 500")).toEqual({ ok: true, verdi: "1500" });
    expect(validerVerdi("tall", "-3")).toEqual({ ok: true, verdi: "-3" });
    expect(validerVerdi("tall", "12a").ok).toBe(false);
  });

  it("tekst uten kontrolltegn og med lengdegrense", () => {
    expect(validerVerdi("tekst", "AS").ok).toBe(true);
    expect(validerVerdi("tekst", "a\u0000b").ok).toBe(false);
    expect(validerVerdi("tekst", "x".repeat(1001)).ok).toBe(false);
  });

  it("nøkkeltyper normaliseres", () => {
    const fnr = lagFnr(3, 4, 1970);
    expect(validerVerdi("fnr", `${fnr.slice(0, 6)} ${fnr.slice(6)}`)).toEqual({ ok: true, verdi: fnr });
    expect(validerVerdi("orgnr", "123")).toEqual({ ok: false, feil: "er ikke et gyldig orgnr: må ha 9 sifre" });
  });

  it("ukjent type", () => {
    expect(validerVerdi("bilde", "x").ok).toBe(false);
  });
});

describe("hele skjemaet", () => {
  const defs = [def("fra", "dato"), def("til", "dato"), def("orgform", "tekst", false)];

  it("gir parameterne som sendes", () => {
    expect(validerSkjema(defs, { fra: "01.01.2000", til: "31.12.2025", orgform: "" })).toEqual({
      ok: true,
      parametre: { fra: "2000-01-01", til: "2025-12-31" },
    });
  });

  it("påkrevde felt og feil per felt", () => {
    expect(validerSkjema(defs, { fra: "", til: "32.01.2025" })).toEqual({
      ok: false,
      feil: { fra: "må fylles ut", til: "er ikke en gyldig dato" },
    });
  });

  it("lister deles på linjeskift, komma og semikolon", () => {
    expect(delListe("tall", "1, 2;3\n4")).toEqual(["1", "2", "3", "4"]);
    expect(delListe("tekst", "a, b\nc")).toEqual(["a, b", "c"]);
    expect(validerSkjema([def("aar", "tall", true, true)], { aar: "2024\n2025" })).toEqual({ ok: true, parametre: { aar: ["2024", "2025"] } });
    expect(validerSkjema([def("aar", "tall", true, true)], { aar: "2024\nx" })).toEqual({ ok: false, feil: { aar: "«x» må være et tall" } });
  });
});
