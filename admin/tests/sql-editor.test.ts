import { describe, expect, it } from "vitest";
import { parameternavn } from "../src/sql-editor";

describe("parameternavn", () => {
  it("finner parametere i rekkefølge, uten :nokler og duplikater", () => {
    expect(parameternavn("SELECT * FROM t WHERE a = :fra AND b < :til AND c = ANY(:nokler) OR a = :fra")).toEqual(["fra", "til"]);
  });
  it("hopper over ::type, tekst og kommentarer", () => {
    const s = "SELECT ':ikke', \"x:ikke\" FROM t -- :ikke\n/* :ikke */ WHERE d = CAST(:dato AS date) AND e = :e::int";
    expect(parameternavn(s)).toEqual(["dato", "e"]);
  });
});
