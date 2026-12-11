// Høyreklikkmenyen «Berik kolonne (Datasheet)». Registreres som en handling i Office og kjører i den
// delte kjøretiden, samme sted som oppgaveruten.
//
// Regler: handlingen skal aldri feile i stillhet, og `event.completed()` skal alltid kalles (ellers
// henger Excel på kommandoen). Ruten åpnes først, så alt som sies, sies der brukeren ser det.

/** Det handlingen trenger av oppgaveruten. */
export interface MenyRute {
  berikFraMeny(apneRute: () => Promise<void>): Promise<void>;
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
    void kjorBerik(hentRute, apneRute).finally(() => {
      event.completed();
    });
  });
}

export async function kjorBerik(hentRute: () => Promise<MenyRute | null>, apneRute: () => Promise<void>): Promise<void> {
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
    await rute.berikFraMeny(apneRute);
  } catch (e) {
    try {
      await apneRute();
    } catch {
      // Ruten kan allerede være åpen.
    }
    rute.visMenyFeil(e);
  }
}
