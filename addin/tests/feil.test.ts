import { describe, expect, it } from "vitest";
import { ApiFeil, ApiKlient } from "../src/api";
import { forklar } from "../src/feil";
import { IkkeInnlogget, type Palogging } from "../src/palogging/flate";

describe("feilmeldinger til brukeren", () => {
  it.each([
    [401, "Logg inn"],
    [403, "dataansvarlig"],
    [429, "Vent litt"],
    [502, "kjørings-ID-en til IT"],
    [504, "færre nøkler"],
  ])("%i forteller hva hun kan gjøre", (status, rad) => {
    const f = forklar(new ApiFeil(status, "Melding fra API-et", "k-123"));
    expect(f.tekst).toBe("Melding fra API-et");
    expect(f.rad).toContain(rad);
    expect(f.kjoringId).toBe("k-123");
  });

  it("standardtekst uten melding fra API-et, og nettfeil", () => {
    expect(forklar(new ApiFeil(504, null)).tekst).toContain("for lang tid");
    expect(forklar(new ApiFeil(0, null)).rad).toContain("VPN");
    expect(forklar(new IkkeInnlogget()).rad).toContain("Logg inn");
    expect(forklar(new Error("x")).tittel).toBe("Noe gikk galt");
  });
});

function falskPalogging(): Palogging & { glemt: number } {
  return {
    type: "keycloak",
    glemt: 0,
    hentToken: () => Promise.resolve("tok"),
    bruker: () => "sb",
    glem() {
      this.glemt++;
    },
    loggUt: () => Promise.resolve(),
  };
}

describe("API-klienten", () => {
  it("sender token og JSON, og leser norske feil med kjørings-ID", async () => {
    const kall: { url: string; init: RequestInit | undefined }[] = [];
    const p = falskPalogging();
    const api = new ApiKlient("https://api.kunde.no", p, (url, init) => {
      kall.push({ url: url instanceof Request ? url.url : url.toString(), init });
      return Promise.resolve(new Response(JSON.stringify({ detail: "Du har nådd grensen", kjoring_id: "k1" }), { status: 429 }));
    });
    await expect(api.kjor(3, { fra: "2000-01-01" }, "sak")).rejects.toMatchObject({ status: 429, detalj: "Du har nådd grensen", kjoringId: "k1" });
    expect(kall[0]?.url).toBe("https://api.kunde.no/api/v1/kjor/3");
    expect(kall[0]?.init?.headers).toMatchObject({ Authorization: "Bearer tok", "Content-Type": "application/json" });
    expect(JSON.parse(kall[0]?.init?.body as string)).toEqual({ parametre: { fra: "2000-01-01" }, formaal: "sak" });
    expect(p.glemt).toBe(0);
  });

  it("401 glemmer tokenet; nettfeil gir status 0", async () => {
    const p = falskPalogging();
    const api401 = new ApiKlient("https://a", p, () => Promise.resolve(new Response("ikke json", { status: 401 })));
    await expect(api401.katalog()).rejects.toMatchObject({ status: 401, detalj: null });
    expect(p.glemt).toBe(1);
    const nede = new ApiKlient("https://a", p, () => Promise.reject(new TypeError("Failed to fetch")));
    await expect(nede.katalog("fnr")).rejects.toMatchObject({ status: 0 });
  });
});
