import { describe, expect, it } from "vitest";
import { BERIK_HANDLING, kjorBerik, registrerHandlinger, type MenyRute, type OfficeHandlinger } from "../src/meny";

type Handling = (event: { completed: () => void }) => void;

function fakeOffice(): { office: OfficeHandlinger; handlinger: Map<string, Handling> } {
  const handlinger = new Map<string, Handling>();
  return {
    office: {
      associate(navn, handling) {
        handlinger.set(navn, handling);
      },
    },
    handlinger,
  };
}

function rute(oppforsel: (apne: () => Promise<void>) => Promise<void>): MenyRute & { feil: unknown[]; kall: number } {
  const r = {
    feil: [] as unknown[],
    kall: 0,
    berikFraMeny: async (apne: () => Promise<void>) => {
      r.kall++;
      await oppforsel(apne);
    },
    visMenyFeil: (f: unknown) => {
      r.feil.push(f);
    },
  };
  return r;
}

/** Kjører handlingen som Excel ville, og venter til completed() er kalt. */
function utfor(handling: Handling): Promise<void> {
  return new Promise((ok) => {
    handling({ completed: ok });
  });
}

describe("høyreklikkmenyen", () => {
  it("handlingen er registrert under navnet manifestet peker på", async () => {
    const manifest = await import("node:fs").then((fs) => fs.readFileSync(new URL("../manifest/manifest.mal.xml", import.meta.url), "utf8"));
    expect(manifest).toContain(`<FunctionName>${BERIK_HANDLING}</FunctionName>`);
    const { office, handlinger } = fakeOffice();
    registrerHandlinger(office, () => Promise.resolve(null), () => Promise.resolve());
    expect([...handlinger.keys()]).toEqual([BERIK_HANDLING]);
  });

  it("kaller berikelsen og completed()", async () => {
    const { office, handlinger } = fakeOffice();
    const r = rute(() => Promise.resolve());
    registrerHandlinger(office, () => Promise.resolve(r), () => Promise.resolve());
    await utfor(handlinger.get(BERIK_HANDLING) as Handling);
    expect(r.kall).toBe(1);
    expect(r.feil).toEqual([]);
  });

  it("gir ruten åpningen, så den kan åpnes før noe annet", async () => {
    const hendelser: string[] = [];
    const r = rute(async (apne) => {
      await apne();
      hendelser.push("berik");
    });
    await kjorBerik(() => Promise.resolve(r), () => {
      hendelser.push("apnet");
      return Promise.resolve();
    });
    expect(hendelser).toEqual(["apnet", "berik"]);
  });

  it("en feil vises i oppgaveruten, og completed() kalles likevel", async () => {
    const { office, handlinger } = fakeOffice();
    let apnet = 0;
    const r = rute(() => Promise.reject(new Error("noe gikk galt")));
    registrerHandlinger(office, () => Promise.resolve(r), () => {
      apnet++;
      return Promise.resolve();
    });
    await utfor(handlinger.get(BERIK_HANDLING) as Handling);
    expect(r.feil).toHaveLength(1);
    expect(apnet).toBe(1);
  });

  it("starter ikke ruten, åpnes den likevel og completed() kalles", async () => {
    const { office, handlinger } = fakeOffice();
    let apnet = 0;
    registrerHandlinger(office, () => Promise.resolve(null), () => {
      apnet++;
      return Promise.resolve();
    });
    await utfor(handlinger.get(BERIK_HANDLING) as Handling);
    expect(apnet).toBe(1);
  });

  it("completed() kalles også når selve åpningen og starten kaster", async () => {
    const { office, handlinger } = fakeOffice();
    registrerHandlinger(office, () => Promise.reject(new Error("start feilet")), () => Promise.reject(new Error("kan ikke åpne")));
    await utfor(handlinger.get(BERIK_HANDLING) as Handling);
  });
});
