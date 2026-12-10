import { describe, expect, it } from "vitest";
import { navnOgId } from "../src/dom";
import { parametertekst } from "../src/sider/logg";
import { celletekst } from "../src/sider/sporring";

describe("visning", () => {
  it("viser navn og ID side om side, uten å gjenta ID-en", () => {
    expect(navnOgId("Saksbehandlere", "a1b2")).toBe("Saksbehandlere (a1b2)");
    expect(navnOgId("", "a1b2")).toBe("a1b2");
    expect(navnOgId("a1b2", "a1b2")).toBe("a1b2");
  });
  it("korter ned lange nøkkellister i loggen", () => {
    expect(parametertekst({ nokler: ["1", "2", "3", "4"], fra: "2024-01-01" })).toBe("nokler=4 stk., fra=2024-01-01");
    expect(parametertekst({ nokler: ["1", "2"] })).toBe("nokler=1|2");
  });
  it("viser celler som tekst", () => {
    expect(celletekst(null)).toBe("");
    expect(celletekst(12.5)).toBe("12.5");
    expect(celletekst({ a: 1 })).toBe('{"a":1}');
  });
});
