import { describe, expect, it } from "vitest";
import { NOKKELOVERSKRIFT, STATUSKOLONNE, analyser, del, koble, type Berikelsessvar } from "../src/berik";
import { lagFnr } from "./hjelp";

const a = lagFnr(1, 1, 1990);
const b = lagFnr(2, 2, 1991);
const c = lagFnr(3, 3, 1992);

function svar(rader: (string | null)[][], ugyldige: { verdi: string; grunn: string }[] = []): Berikelsessvar {
  return { kolonner: ["nokkel", "fornavn", "etternavn"], rader, ugyldige_nokler: ugyldige };
}

describe("kobling av berikelsesrader via nokkel", () => {
  const celler = ["Fødselsnummer", `${b.slice(0, 6)} ${b.slice(6)}`, null, a, "12345678901", c, a];
  const analyse = analyser(celler);

  it("legger hver rad ved riktig celle, også når svaret kommer i en annen rekkefølge", () => {
    const u = koble(celler, analyse, [
      svar([[a, "Ola", "Nordmann"], [b, "Kari", "Nordmann"]], [{ verdi: "12345678901", grunn: "ugyldig dato" }]),
    ]);
    expect(u.kolonner).toEqual(["fornavn", "etternavn", STATUSKOLONNE]);
    expect(u.rader).toEqual([
      ["fornavn", "etternavn", STATUSKOLONNE],
      ["Kari", "Nordmann", null],
      [null, null, null],
      ["Ola", "Nordmann", null],
      [null, null, "Ugyldig: ugyldig dato"],
      [null, null, "Ingen treff"],
      ["Ola", "Nordmann", null],
    ]);
    expect(u.ugyldige).toEqual([4]);
    expect([u.antallTreff, u.antallUtenTreff, u.antallFlereTreff]).toEqual([3, 1, 0]);
  });

  it("flere treff (B19): ingen verdier, bare antall i statuskolonnen; radene i arket flyttes aldri", () => {
    const u = koble([a, b], analyser([a, b]), [svar([[a, "Ola", "N"], [b, "Kari", "N"], [a, "Ola", "M"], [a, "Per", "M"]])]);
    expect(u.rader).toEqual([
      [null, null, "3 treff – bruk Hent data"],
      ["Kari", "N", null],
    ]);
    expect([u.antallTreff, u.antallFlereTreff]).toEqual([1, 1]);
  });

  it("serveren har det siste ordet om ugyldige nøkler", () => {
    const u = koble([a], analyser([a]), [svar([], [{ verdi: a, grunn: "sperret" }])]);
    expect(u.rader).toEqual([[null, null, "Ugyldig: sperret"]]);
  });

  it("kolonnetypene følger de nye kolonnene (uten nokkel), og statuskolonnen er tekst", () => {
    const med = { ...svar([[a, "Ola", "N"]]), kolonner: ["nokkel", "fornavn", "stiftet"], kolonnetyper: ["tekst", "tekst", "dato"] };
    const u = koble([a, b], analyser([a, b]), [med]);
    expect(u.typer).toEqual(["tekst", "dato", "tekst"]);
    expect(koble([a, b], analyser([a, b]), [svar([[a, "Ola", "N"]])]).typer).toBeUndefined();
  });

  describe("statuskolonnen", () => {
    it("kommer ikke når alle nøklene har ett treff", () => {
      const celler = ["Fødselsnummer", a, null, b];
      const med = { ...svar([[a, "Ola", "N"], [b, "Kari", "N"]]), kolonnetyper: ["tekst", "tekst", "tekst"] };
      const u = koble(celler, analyser(celler), [med]);
      expect(u.harStatus).toBe(false);
      expect(u.kolonner).toEqual(["fornavn", "etternavn"]);
      expect(u.typer).toEqual(["tekst", "tekst"]);
      expect(u.rader).toEqual([["fornavn", "etternavn"], ["Ola", "N"], [null, null], ["Kari", "N"]]);
      expect([u.antallTreff, u.antallUtenTreff, u.antallFlereTreff]).toEqual([2, 0, 0]);
    });

    it.each([
      ["ingen treff", [[a, "Ola", "N"]], [], "Ingen treff"],
      ["flere treff", [[a, "Ola", "N"], [b, "Kari", "N"], [b, "Kari", "M"]], [], "2 treff – bruk Hent data"],
      ["ugyldig nøkkel", [[a, "Ola", "N"], [b, "Kari", "N"]], [{ verdi: b, grunn: "sperret" }], "Ugyldig: sperret"],
    ])("kommer når en nøkkel har %s", (_navn, rader, ugyldige, status) => {
      const u = koble([a, b], analyser([a, b]), [svar(rader, ugyldige)]);
      expect(u.harStatus).toBe(true);
      expect(u.kolonner.at(-1)).toBe(STATUSKOLONNE);
      expect(u.rader.map((r) => r.at(-1))).toContain(status);
    });
  });

  it("standardoverskriften på nøkkelkolonnen følger typen", () => {
    expect(NOKKELOVERSKRIFT).toEqual({
      fnr: "Fødselsnummer",
      orgnr: "Organisasjonsnummer",
      kontonr: "Kontonummer",
      regnr: "Kjennemerke",
      kundenr: "Kundenummer",
      varenr: "Varenummer",
    });
  });

  it("slår sammen svar fra flere kall", () => {
    const u = koble([a, b], analyser([a, b]), [svar([[a, "Ola", "N"]]), svar([[b, "Kari", "N"]])]);
    expect(u.rader.map((r) => r[0])).toEqual(["Ola", "Kari"]);
  });

  it("svar uten nokkel er en feil", () => {
    expect(() => koble([a], analyser([a]), [{ kolonner: ["x"], rader: [], ugyldige_nokler: null }])).toThrow("nokkel");
  });

  it("deler nøklene i kall", () => {
    expect(del([1, 2, 3, 4, 5], 2)).toEqual([[1, 2], [3, 4], [5]]);
  });
});
