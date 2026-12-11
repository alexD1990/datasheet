import { describe, expect, it, vi } from "vitest";
import { Api, ApiFeil, feiltekst, sporrestreng } from "../src/api";
import type { Palogging } from "@tillegg/palogging/flate";

const palogging = (): Palogging & { glemt: number } => {
  const p = {
    type: "keycloak" as const,
    glemt: 0,
    hentToken: () => Promise.resolve("tok"),
    bruker: () => "a",
    glem() {
      p.glemt++;
    },
    loggUt: () => Promise.resolve(),
  };
  return p;
};

describe("feiltekst", () => {
  it("bruker API-ets melding", () => {
    expect(feiltekst(409, { detail: "Versjonen er publisert" })).toBe("Versjonen er publisert");
  });
  it("slår sammen valideringsfeil", () => {
    const d = { detail: [{ loc: ["body", "navn"], msg: "Value error, navnet mangler" }, { loc: ["query", "fra"], msg: "ugyldig dato" }] };
    expect(feiltekst(422, d)).toBe("navn: navnet mangler; query.fra: ugyldig dato");
  });
  it("har standardtekster", () => {
    expect(feiltekst(403, null)).toBe("Du har ikke tilgang til dette.");
    expect(feiltekst(500, "x")).toBe("Noe gikk galt (HTTP 500).");
  });
});

describe("Api", () => {
  it("sender tokenet og JSON, og gir null for 204", async () => {
    const hent = vi.fn<typeof fetch>(() => Promise.resolve(new Response(null, { status: 204 })));
    const api = new Api(palogging(), "http://x", hent);
    expect(await api.kall("DELETE", "/admin/versjoner/3")).toBeNull();
    const [url, init] = hent.mock.calls[0] ?? [];
    expect(url).toBe("http://x/api/v1/admin/versjoner/3");
    expect((init?.headers as Record<string, string>).Authorization).toBe("Bearer tok");
  });
  it("glemmer tokenet ved 401 og kaster ApiFeil", async () => {
    const p = palogging();
    const hent = () => Promise.resolve(Response.json({ detail: "Utløpt" }, { status: 401 }));
    const api = new Api(p, "", hent);
    await expect(api.get("/meg")).rejects.toEqual(new ApiFeil(401, "Utløpt"));
    expect(p.glemt).toBe(1);
  });
  it("gir status 0 når nettet svikter", async () => {
    const api = new Api(palogging(), "", () => Promise.reject(new Error("nett")));
    await expect(api.get("/meg")).rejects.toMatchObject({ status: 0 });
  });
  it("henter filnavnet fra Content-Disposition", async () => {
    const hent = () =>
      Promise.resolve(new Response("a;b", { headers: { "Content-Disposition": 'attachment; filename="revisjonslogg-1.csv"' } }));
    const f = await new Api(palogging(), "", hent).fil("/styring/logg.csv");
    expect(f.navn).toBe("revisjonslogg-1.csv");
    expect(await f.data.text()).toBe("a;b");
  });
});

describe("sporrestreng", () => {
  it("dropper tomme verdier og koder resten", () => {
    expect(sporrestreng({ bruker: "a b", fra: "", til: null, side: 2, test: false })).toBe("?bruker=a+b&side=2&test=false");
    expect(sporrestreng({})).toBe("");
  });
});
