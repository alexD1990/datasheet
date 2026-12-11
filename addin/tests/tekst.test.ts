import { describe, expect, it } from "vitest";
import { antall, visVerdi } from "../src/tekst";

describe("entall og flertall", () => {
  it("1 er entall, alt annet er flertall (også 0)", () => {
    expect(antall(1, "tom celle", "tomme celler")).toBe("1 tom celle");
    expect(antall(2, "tom celle", "tomme celler")).toBe("2 tomme celler");
    expect(antall(0, "rad", "rader")).toBe("0 rader");
    expect(antall(1, "nøkkel", "nøkler")).toBe("1 nøkkel");
  });
});

describe("visning av verdier", () => {
  it("null og tomt vises som «–»", () => {
    expect(visVerdi(null)).toBe("–");
    expect(visVerdi(undefined)).toBe("–");
    expect(visVerdi("")).toBe("–");
    expect(visVerdi([])).toBe("–");
  });

  it("datoer vises som dd.mm.åååå", () => {
    expect(visVerdi("2000-01-31")).toBe("31.01.2000");
    expect(visVerdi("2026-12-11T10:05:00+01:00")).toBe("11.12.2026 10:05");
  });

  it("lister, tall og tekst", () => {
    expect(visVerdi(["AS", null, "SA"])).toBe("AS, –, SA");
    expect(visVerdi(0)).toBe("0");
    expect(visVerdi(false)).toBe("nei");
    expect(visVerdi("AS")).toBe("AS");
  });
});
