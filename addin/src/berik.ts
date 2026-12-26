// «Berik kolonne» uten Excel: gjenkjenn nøkkeltypen i en markering, og koble svaret fra /berik til
// riktig rad via kolonnen `nokkel`.
//
// Regler (se også docs/fremdrift.md, V-valgene for fase 2):
// - Tomme celler hoppes over og får tomme celler i de nye kolonnene.
// - Første celle i markeringen er en overskrift hvis den har bokstaver og ikke er en gyldig nøkkel.
// - Typen er den flest verdier er gyldige for. Likt: fnr, så orgnr, så kontonr.
// - Én treff: verdiene. Ingen treff: «Ingen treff» i statuskolonnen. Flere treff (B19): ingen
//   verdier, og «N treff – bruk Hent data» i statuskolonnen. Uten ORDER BY er «første rad»
//   tilfeldig, og en verdi som ser riktig ut, men er feil, er verre enn en tom celle.
//   Radene i arket flyttes aldri, og rader settes aldri inn.
// - Ugyldige nøkler (fra serveren, som har det siste ordet): «Ugyldig: <grunn>» i statuskolonnen.
import type { Celleverdi } from "./excel/flate";
import { NOKKELTYPER, erTom, proev, type Nokkeltype } from "./nokkeltyper";

/** Statusteksten ved flere treff for én nøkkel (B19). */
export const flereTreff = (n: number): string => `${String(n)} treff – bruk Hent data`;

export const STATUSKOLONNE = "Datasheet-status";

/** Standardoverskriften på nøkkelkolonnen når tillegget skriver den (B24). */
export const NOKKELOVERSKRIFT: Record<Nokkeltype, string> = {
  fnr: "Fødselsnummer",
  orgnr: "Organisasjonsnummer",
  kontonr: "Kontonummer",
  regnr: "Kjennemerke",
  kundenr: "Kundenummer",
  varenr: "Varenummer",
};

export interface Analyse {
  /** Typen flest verdier er gyldige for, eller null hvis ingen er gyldige. */
  type: Nokkeltype | null;
  /** Antall gyldige verdier per type. */
  gyldigePerType: Record<Nokkeltype, number>;
  /** Første celle er en overskrift. */
  overskrift: boolean;
  /** Verdiene som skal sendes (ikke tomme, ikke overskriften), i rekkefølge, uten duplikater. */
  verdier: string[];
  antallTomme: number;
  /** Antall som er ugyldige for den valgte typen (etter tillegget; serveren avgjør). */
  antallUgyldige: number;
}

/** Teksten som sendes til serveren for en celle. Tall uten desimaler skrives som heltall. */
export function somNokkeltekst(verdi: Celleverdi): string {
  if (typeof verdi === "number") return Number.isInteger(verdi) ? verdi.toFixed(0) : String(verdi);
  if (verdi === null) return "";
  return String(verdi).trim();
}

export function analyser(celler: readonly Celleverdi[]): Analyse {
  const gyldigePerType: Record<Nokkeltype, number> = {
    fnr: 0,
    orgnr: 0,
    kontonr: 0,
    regnr: 0,
    kundenr: 0,
    varenr: 0,
  };
  const forste = celler[0];
  const forsteErGyldigNokkel =
    forste !== undefined &&
    !erTom(forste) &&
    NOKKELTYPER.some((t) => "nokkel" in proev(t, somNokkeltekst(forste)));
  const kandidatOverskrift = typeof forste === "string" && /\p{L}/u.test(forste) && !forsteErGyldigNokkel;
  const data = celler.map((c, i) => ({ c, i })).filter(({ c, i }) => !erTom(c) && !(i === 0 && kandidatOverskrift));
  for (const { c } of data) {
    for (const t of NOKKELTYPER) if ("nokkel" in proev(t, somNokkeltekst(c))) gyldigePerType[t]++;
  }
  let type: Nokkeltype | null = null;
  for (const t of NOKKELTYPER) if (gyldigePerType[t] > 0 && (type === null || gyldigePerType[t] > gyldigePerType[type])) type = t;
  const overskrift = kandidatOverskrift && (type === null || !("nokkel" in proev(type, somNokkeltekst(forste))));
  const verdier = [...new Set(data.filter(({ i }) => !(i === 0 && overskrift)).map(({ c }) => somNokkeltekst(c)))];
  return {
    type,
    gyldigePerType,
    overskrift,
    verdier,
    antallTomme: celler.filter(erTom).length,
    antallUgyldige: type === null ? verdier.length : verdier.filter((v) => !("nokkel" in proev(type, v))).length,
  };
}

export interface Berikelsessvar {
  kolonner: string[];
  rader: Celleverdi[][];
  ugyldige_nokler: { verdi: string; grunn: string }[] | null;
  kolonnetyper?: string[];
}

export interface Utfall {
  /** Overskriftene på de nye kolonnene: svarets kolonner uten `nokkel`, og statuskolonnen når minst én nøkkel har en status. */
  kolonner: string[];
  /** Er statuskolonnen med som siste kolonne? Bare når minst én nøkkel er uten treff, har flere treff eller er ugyldig. */
  harStatus: boolean;
  /** Typen til hver av de nye kolonnene (statuskolonnen er tekst), eller undefined uten typer fra API-et. */
  typer: string[] | undefined;
  /** Én rad per celle i markeringen (også overskrift og tomme), i samme rekkefølge. */
  rader: Celleverdi[][];
  /** Indeksene (i markeringen) til celler med ugyldig nøkkel, for synlig merking. */
  ugyldige: number[];
  antallTreff: number;
  antallUtenTreff: number;
  antallFlereTreff: number;
}

/** Kobler svarene (ett per kall) til cellene i markeringen via `nokkel`. */
export function koble(
  celler: readonly Celleverdi[],
  analyse: Analyse,
  svar: readonly Berikelsessvar[],
): Utfall {
  const type = analyse.type;
  const forste = svar[0];
  const kolonner = forste ? forste.kolonner : ["nokkel"];
  const nokkelIndeks = kolonner.indexOf("nokkel");
  if (nokkelIndeks < 0) throw new Error("svaret mangler kolonnen nokkel");
  const nye = kolonner.filter((_, i) => i !== nokkelIndeks);
  const treff = new Map<string, Celleverdi[][]>();
  const ugyldigFraServer = new Map<string, string>();
  for (const s of svar) {
    for (const rad of s.rader) {
      const n = String(rad[nokkelIndeks]);
      const liste = treff.get(n) ?? [];
      liste.push(rad.filter((_, i) => i !== nokkelIndeks));
      treff.set(n, liste);
    }
    for (const u of s.ugyldige_nokler ?? []) ugyldigFraServer.set(u.verdi, u.grunn);
  }

  // Typene fra første svar som har rader (ellers er alle kolonner «tekst» fordi ingen verdier finnes).
  const medTyper = svar.find((s) => s.kolonnetyper && s.rader.length > 0)?.kolonnetyper ?? forste?.kolonnetyper;
  const typer = medTyper ? [...medTyper.filter((_, i) => i !== nokkelIndeks), "tekst"] : undefined;
  const tom = (): Celleverdi[] => nye.map(() => null);
  const rader: Celleverdi[][] = [];
  const ugyldige: number[] = [];
  let antallTreff = 0;
  let antallUtenTreff = 0;
  let antallFlereTreff = 0;
  celler.forEach((celle, i) => {
    if (i === 0 && analyse.overskrift) {
      rader.push([...nye, STATUSKOLONNE]);
      return;
    }
    if (erTom(celle)) {
      rader.push([...tom(), null]);
      return;
    }
    const tekst = somNokkeltekst(celle);
    const grunnServer = ugyldigFraServer.get(tekst);
    const klient = type === null ? { grunn: "ukjent nøkkeltype" } : proev(type, tekst);
    if (grunnServer !== undefined || "grunn" in klient) {
      ugyldige.push(i);
      rader.push([...tom(), `Ugyldig: ${grunnServer ?? ("grunn" in klient ? klient.grunn : "")}`]);
      return;
    }
    const funnet = treff.get(klient.nokkel) ?? [];
    if (funnet.length === 0) {
      antallUtenTreff++;
      rader.push([...tom(), "Ingen treff"]);
    } else if (funnet.length === 1) {
      antallTreff++;
      rader.push([...(funnet[0] ?? tom()), null]);
    } else {
      antallFlereTreff++;
      rader.push([...tom(), flereTreff(funnet.length)]);
    }
  });
  // Når alle har ett treff, trengs ingen statuskolonne (den ville bare vært tom).
  const harStatus = antallUtenTreff + antallFlereTreff + ugyldige.length > 0;
  if (!harStatus) {
    return { kolonner: nye, harStatus, typer: typer?.slice(0, -1), rader: rader.map((r) => r.slice(0, -1)), ugyldige, antallTreff, antallUtenTreff, antallFlereTreff };
  }
  return { kolonner: [...nye, STATUSKOLONNE], harStatus, typer, rader, ugyldige, antallTreff, antallUtenTreff, antallFlereTreff };
}

/** Deler en liste i biter på høyst `storrelse`. */
export function del<T>(liste: readonly T[], storrelse: number): T[][] {
  const ut: T[][] = [];
  for (let i = 0; i < liste.length; i += storrelse) ut.push(liste.slice(i, i + storrelse));
  return ut;
}
