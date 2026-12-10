// Det sidene får: API-et, hvem som er innlogget, og meldinger.
import type { Api, Meg, Rolle } from "./api";

export interface Kontekst {
  api: Api;
  meg: Meg;
  har(...roller: Rolle[]): boolean;
  /** Viser en melding øverst på siden. */
  melding(tekst: string, type?: "ok" | "feil"): void;
  naviger(sti: string): void;
}

/** Kjører en handling og viser feilen som melding i stedet for å kaste. */
export async function forsok(k: Kontekst, gjor: () => Promise<void>): Promise<void> {
  try {
    await gjor();
  } catch (e) {
    k.melding(e instanceof Error ? e.message : String(e), "feil");
  }
}
