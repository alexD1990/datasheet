// Feilmeldinger til brukeren: API-ets norske melding og hva hun kan gjøre.
import { ApiFeil } from "./api";
import { IkkeInnlogget } from "./palogging/flate";

export interface Forklaring {
  tittel: string;
  tekst: string;
  /** Hva brukeren kan gjøre. */
  rad: string;
  kjoringId: string | null;
}

export function forklar(feil: unknown): Forklaring {
  if (feil instanceof IkkeInnlogget) {
    return { tittel: "Ikke logget inn", tekst: feil.message, rad: "Trykk «Logg inn» og prøv igjen.", kjoringId: null };
  }
  if (!(feil instanceof ApiFeil)) {
    const tekst = feil instanceof Error ? feil.message : String(feil);
    return { tittel: "Noe gikk galt", tekst, rad: "Prøv igjen. Kontakt IT hvis det fortsetter.", kjoringId: null };
  }
  const k = feil.kjoringId;
  const d = feil.detalj;
  switch (feil.status) {
    case 0:
      return {
        tittel: "Får ikke kontakt med Datasheet",
        tekst: "Tillegget nådde ikke Datasheet-tjenesten.",
        rad: "Sjekk at du er på jobbnettet eller VPN, og prøv igjen. Kontakt IT hvis det fortsetter.",
        kjoringId: null,
      };
    case 400:
      return { tittel: "Kan ikke kjøres", tekst: d ?? "Forespørselen er ikke gyldig.", rad: "Rett feltene og prøv igjen.", kjoringId: k };
    case 401:
      return {
        tittel: "Innloggingen har gått ut",
        tekst: d ?? "Du er ikke logget inn, eller innloggingen har gått ut.",
        rad: "Trykk «Logg inn» og prøv igjen.",
        kjoringId: k,
      };
    case 403:
      return {
        tittel: "Ingen tilgang",
        tekst: d ?? "Du har ikke tilgang til dette.",
        rad: "Be lederen din eller dataansvarlig om tilgang hvis du trenger den i arbeidet.",
        kjoringId: k,
      };
    case 404:
      return {
        tittel: "Finnes ikke",
        tekst: d ?? "Spørringen finnes ikke lenger, eller du har ikke tilgang til den.",
        rad: "Velg spørringen på nytt fra listen.",
        kjoringId: k,
      };
    case 429:
      return {
        tittel: "For mange kjøringer",
        tekst: d ?? "Du har nådd grensen for kjøringer i timen.",
        rad: "Vent litt og prøv igjen. Grensen gjelder siste time.",
        kjoringId: k,
      };
    case 502:
      return {
        tittel: "Datavarehuset svarte med en feil",
        tekst: d ?? "Datavarehuset svarte med en feil.",
        rad: "Prøv igjen om litt. Fortsetter det, gi kjørings-ID-en til IT.",
        kjoringId: k,
      };
    case 504:
      return {
        tittel: "Spørringen tok for lang tid",
        tekst: d ?? "Spørringen tok for lang tid og ble avbrutt.",
        rad: "Prøv med færre nøkler eller en kortere periode. Fortsetter det, gi kjørings-ID-en til IT.",
        kjoringId: k,
      };
    default:
      return {
        tittel: "Noe gikk galt",
        tekst: d ?? `Datasheet svarte med feil ${feil.status}.`,
        rad: "Prøv igjen. Kontakt IT hvis det fortsetter, og oppgi kjørings-ID-en hvis den vises.",
        kjoringId: k,
      };
  }
}
