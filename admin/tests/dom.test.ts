import { describe, expect, it } from "vitest";
import { antall, navnOgId, visVerdi } from "../src/dom";
import { kjoringLenke, parametertekst } from "../src/sider/logg";
import { celletekst } from "../src/sider/sporring";

describe("visning", () => {
  it("viser navn og ID side om side (grupper), uten å gjenta ID-en", () => {
    expect(navnOgId("Saksbehandlere", "a1b2")).toBe("Saksbehandlere (a1b2)");
    expect(navnOgId("", "a1b2")).toBe("a1b2");
    expect(navnOgId("a1b2", "a1b2")).toBe("a1b2");
  });
  it("korter ned lange nøkkellister i loggen", () => {
    expect(parametertekst({ nokler: ["1", "2", "3", "4"], fra: "2024-01-01" })).toBe("nokler=4 stk., fra=2024-01-01");
    expect(parametertekst({ nokler: ["1", "2"] })).toBe("nokler=1|2");
  });
  it("viser tomme parametere som «–», ikke som «null»", () => {
    expect(parametertekst({ orgform: null, fra: "2000-01-01" })).toBe("orgform=–, fra=2000-01-01");
    expect(parametertekst({ a: undefined, b: "", c: [] })).toBe("a=–, b=–, c=–");
    expect(parametertekst({ a: 0, b: false })).toBe("a=0, b=false");
    expect(visVerdi(null)).toBe("–");
    expect(visVerdi(["x", null])).toBe("x|–");
    expect(visVerdi({ a: 1 })).toBe('{"a":1}');
  });
  it("viser celler som tekst", () => {
    expect(celletekst(null)).toBe("");
    expect(celletekst(12.5)).toBe("12.5");
    expect(celletekst({ a: 1 })).toBe('{"a":1}');
  });
  it("entall og flertall", () => {
    expect(antall(1, "kjøring", "kjøringer")).toBe("1 kjøring");
    expect(antall(0, "kjøring", "kjøringer")).toBe("0 kjøringer");
    expect(antall(2, "rad", "rader")).toBe("2 rader");
    expect(antall(1, "rad", "rader")).toBe("1 rad");
  });
  it("lenken til en kjøring i loggen", () => {
    expect(kjoringLenke("9f4dca6c-9495-456b-92d8-1fd665e5ed95")).toBe("#/logg/9f4dca6c-9495-456b-92d8-1fd665e5ed95");
  });
});
