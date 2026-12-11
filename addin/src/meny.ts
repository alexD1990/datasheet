// Høyreklikkmenyen «Berik kolonne (Datasheet)». Registreres som en handling i Office og kjører i den
// delte kjøretiden, samme sted som oppgaveruten.
//
// Regler: handlingen skal aldri feile i stillhet, og `event.completed()` skal alltid kalles (ellers
// henger Excel på kommandoen). Ruten åpnes først, så alt som sies, sies der brukeren ser det.

/** Det handlingen trenger av oppgaveruten. */
export interface MenyRute {
  /** `startet` kalles når ruten er åpnet og berikelsen er i gang, før brukeren har svart på spørsmål i ruten. */
  berikFraMeny(apneRute: () => Promise<void>, startet: () => void): Promise<void>;
  visMenyFeil(feil: unknown): void;
}

/** Det vi bruker av `Office.actions` og kommandohendelsen. */
export interface OfficeHandlinger {
  associate(navn: string, handling: (event: { completed: () => void }) => void): void;
}

export const BERIK_HANDLING = "berikKolonne";

/**
 * Knytter navnet i manifestet (`FunctionName`) til handlingen. `hentRute` gir oppgaveruten når den er
 * startet, eller null hvis den ikke kunne starte; `apneRute` åpner oppgaveruten i Excel.
 */
export function registrerHandlinger(office: OfficeHandlinger, hentRute: () => Promise<MenyRute | null>, apneRute: () => Promise<void>): void {
  office.associate(BERIK_HANDLING, (event) => {
    // completed() kalles én gang: så snart berikelsen er startet (Excel skal ikke vente på svar i ruten),
    // og ellers når handlingen er ferdig eller feilet.
    let ferdig = false;
    const fullfor = (): void => {
      if (ferdig) return;
      ferdig = true;
      event.completed();
    };
    void kjorBerik(hentRute, apneRute, fullfor).finally(fullfor);
  });
}

export async function kjorBerik(
  hentRute: () => Promise<MenyRute | null>,
  apneRute: () => Promise<void>,
  startet: () => void = () => undefined,
): Promise<void> {
  let rute: MenyRute | null;
  try {
    rute = await hentRute();
  } catch {
    rute = null;
  }
  if (!rute) {
    // Oppgaveruten startet ikke; den viser selv hvorfor. Vi åpner den så brukeren ser det.
    try {
      await apneRute();
    } catch {
      // Ingenting mer å gjøre; completed() kalles av kalleren.
    }
    return;
  }
  try {
    await rute.berikFraMeny(apneRute, startet);
  } catch (e) {
    try {
      await apneRute();
    } catch {
      // Ruten kan allerede være åpen.
    }
    rute.visMenyFeil(e);
  }
}
