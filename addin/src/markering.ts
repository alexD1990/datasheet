// Små hjelpere for oppgaveruten, adskilt fra DOM-en så de kan testes uten nettleser.

/**
 * Husker hvor markeringen sto sist ruten så den, og sier fra når den har flyttet seg. Tilleggets egne
 * skrivinger (nytt ark, innsatte rader) flytter også markeringen; ruten setter derfor utgangspunktet på
 * nytt når en jobb er ferdig, så det ikke regnes som at brukeren har markert noe nytt.
 */
export class MarkeringsVakt {
  private basis: string | null = null;

  constructor(private readonly les: () => Promise<string>) {}

  /** Markeringen nå er utgangspunktet. */
  async settBasis(): Promise<void> {
    try {
      this.basis = await this.les();
    } catch {
      this.basis = null;
    }
  }

  /** True når markeringen er en annen enn sist; den nye er da utgangspunktet. */
  async erEndret(): Promise<boolean> {
    let na: string;
    try {
      na = await this.les();
    } catch {
      return false;
    }
    if (na === this.basis) return false;
    this.basis = na;
    return true;
  }
}

/** Holder svar i minnet i økten, én gang per nøkkel. Et kall som feiler, huskes ikke. */
export class Minne<T> {
  private readonly svar = new Map<string, Promise<T>>();

  hent(nokkel: string, last: () => Promise<T>): Promise<T> {
    const funnet = this.svar.get(nokkel);
    if (funnet) return funnet;
    const ny = last();
    this.svar.set(nokkel, ny);
    ny.catch(() => {
      if (this.svar.get(nokkel) === ny) this.svar.delete(nokkel);
    });
    return ny;
  }

  tom(): void {
    this.svar.clear();
  }
}

/** Siste valgte element per nøkkeltype i økten. Ligger bare i minnet. */
export class SisteValg {
  private readonly valg = new Map<string, number>();

  sett(nokkel: string, id: number): void {
    this.valg.set(nokkel, id);
  }

  /** Det husket valget hvis det fortsatt finnes i `ider`, ellers `undefined`. */
  hent(nokkel: string, ider: readonly number[]): number | undefined {
    const id = this.valg.get(nokkel);
    return id !== undefined && ider.includes(id) ? id : undefined;
  }

  tom(): void {
    this.valg.clear();
  }
}
