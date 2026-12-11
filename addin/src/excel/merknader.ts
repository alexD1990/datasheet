// Legger merknader slik at en merknad som ligger i cellen fra før, alltid erstattes. Excel avviser `add`
// når cellen allerede har en merknad, og da ville arket vist kjørings-ID-en fra en eldre kjøring.
import type { Merknad, Merknadsutfall } from "./flate";

/** De tre trinnene mot Excel, hver for seg så en feil i ett ikke ødelegger de andre. */
export interface Merknadstrinn {
  /** Sletter merknaden i cellen hvis den finnes; skal ikke feile når den ikke finnes. */
  slett(m: Merknad): Promise<void>;
  legg(m: Merknad): Promise<void>;
}

export async function erstattMerknader(merknader: readonly Merknad[], trinn: Merknadstrinn): Promise<Merknadsutfall> {
  let lagt = 0;
  const mangler: Merknad[] = [];
  for (const m of merknader) {
    try {
      await trinn.slett(m);
      await trinn.legg(m);
      lagt++;
    } catch {
      // Merknader er til hjelp og skal aldri stoppe skrivingen av dataene. Den gamle skal likevel ikke bli stående.
      try {
        await trinn.slett(m);
      } catch {
        // Kan ikke slettes heller; cellen er meldt som manglende.
      }
      mangler.push(m);
    }
  }
  return { lagt, mangler };
}
