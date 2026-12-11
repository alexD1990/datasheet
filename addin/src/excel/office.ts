// ExcelFlate med Office.js (ekte Excel). Krever ExcelApi 1.9 (getTables, settings, insert).
// Kan ikke kjøres uten Excel; se docs/fremdrift.md, «Det Alex må gjøre».
import { celleadresse } from "../bolker";
import {
  metadataNokkel,
  tolkMetadata,
  type Celleverdi,
  type ExcelFlate,
  type Kolonneformat,
  type Markering,
  type Merknad,
  type Merknadsutfall,
  type Omrade,
  type TabellInfo,
  type TabellMetadata,
} from "./flate";
import { erstattMerknader } from "./merknader";
import { unikt } from "./skriv";

const MERKEFARGE = "#FDE2E1";

const EXCEL_FORMAT: Record<Kolonneformat, string> = {
  standard: "General",
  tekst: "@",
  dato: "dd.mm.yyyy",
  tidspunkt: "dd.mm.yyyy hh:mm",
};

function adresse(o: Omrade): string {
  return `${celleadresse(o.rad, o.kolonne)}:${celleadresse(o.rad + o.rader - 1, o.kolonne + o.kolonner - 1)}`;
}

function fraOffice(v: unknown): Celleverdi {
  if (v === "" || v === undefined || v === null) return null;
  if (typeof v === "string" || typeof v === "number" || typeof v === "boolean") return v;
  return JSON.stringify(v);
}

async function tabellInfo(ctx: Excel.RequestContext, tabell: Excel.Table): Promise<TabellInfo> {
  const r = tabell.getRange();
  const ark = tabell.worksheet;
  tabell.load("id,name");
  r.load("rowIndex,columnIndex,rowCount,columnCount");
  ark.load("name");
  await ctx.sync();
  return {
    id: tabell.id,
    navn: tabell.name,
    omrade: { ark: ark.name, rad: r.rowIndex, kolonne: r.columnIndex, rader: r.rowCount, kolonner: r.columnCount },
  };
}

export class OfficeExcel implements ExcelFlate {
  lesMarkering(): Promise<Markering> {
    return Excel.run(async (ctx) => {
      const valgt = ctx.workbook.getSelectedRange();
      const ark = valgt.worksheet;
      // Hele kolonner markert: bare den delen av arket som er i bruk.
      const brukt = ark.getUsedRangeOrNullObject(true);
      await ctx.sync();
      const omraade = brukt.isNullObject ? valgt : valgt.getIntersectionOrNullObject(brukt);
      await ctx.sync();
      const r = omraade.isNullObject ? valgt.getCell(0, 0) : omraade;
      r.load("values,rowIndex,columnIndex,rowCount,columnCount");
      ark.load("name");
      await ctx.sync();
      return {
        ark: ark.name,
        rad: r.rowIndex,
        kolonne: r.columnIndex,
        rader: r.rowCount,
        kolonner: r.columnCount,
        verdier: (r.values as unknown[][]).map((rad) => rad.map(fraOffice)),
      };
    });
  }

  markeringsadresse(): Promise<string> {
    return Excel.run(async (ctx) => {
      const r = ctx.workbook.getSelectedRange();
      r.load("address");
      await ctx.sync();
      return r.address;
    });
  }

  lesOmrade(o: Omrade): Promise<Celleverdi[][]> {
    return Excel.run(async (ctx) => {
      const r = ctx.workbook.worksheets.getItem(o.ark).getRange(adresse(o));
      r.load("values");
      await ctx.sync();
      return (r.values as unknown[][]).map((rad) => rad.map(fraOffice));
    });
  }

  skrivBolk(ark: string, rad: number, kolonne: number, verdier: Celleverdi[][], formater: Kolonneformat[]): Promise<void> {
    if (verdier.length === 0) return Promise.resolve();
    return Excel.run(async (ctx) => {
      const bredde = verdier[0]?.length ?? 0;
      const r = ctx.workbook.worksheets.getItem(ark).getRange(adresse({ ark, rad, kolonne, rader: verdier.length, kolonner: bredde }));
      // Formatet først: tekst for nøkler og koder (Excel tolker dem ellers som tall eller datoer), ekte
      // datoformat for datoer (verdien er et dagnummer). Koden er den engelske; Excel viser den på norsk.
      r.numberFormat = verdier.map(() => formater.map((f) => EXCEL_FORMAT[f]));
      r.values = verdier.map((rad) => rad.map((v) => (v === null ? "" : v)));
      await ctx.sync();
    });
  }

  settInnRad(ark: string, rad: number): Promise<void> {
    return Excel.run(async (ctx) => {
      ctx.workbook.worksheets.getItem(ark).getRange(`${String(rad + 1)}:${String(rad + 1)}`).insert(Excel.InsertShiftDirection.down);
      await ctx.sync();
    });
  }

  /**
   * Merknader (ExcelApi 1.18) hvis de finnes, ellers kommentarer (1.10). En merknad som ligger i cellen fra før,
   * slettes først, for Excel avviser ellers den nye. Uten støtte for noen av dem mangler alle cellene.
   */
  async leggMerknader(ark: string, merknader: readonly Merknad[]): Promise<Merknadsutfall> {
    if (merknader.length === 0) return { lagt: 0, mangler: [] };
    const bruker = Office.context.requirements.isSetSupported("ExcelApi", "1.18") ? "merknader" : Office.context.requirements.isSetSupported("ExcelApi", "1.10") ? "kommentarer" : null;
    if (bruker === null) return { lagt: 0, mangler: [...merknader] };
    const qualified = (m: Merknad): string => `${ark.replace(/'/g, "''")}!${celleadresse(m.rad, m.kolonne)}`;
    return erstattMerknader(merknader, {
      slett: (m) =>
        Excel.run(async (ctx) => {
          if (bruker === "merknader") {
            const n = ctx.workbook.worksheets.getItem(ark).notes.getItemOrNullObject(celleadresse(m.rad, m.kolonne));
            await ctx.sync();
            if (!n.isNullObject) {
              n.delete();
              await ctx.sync();
            }
          } else {
            try {
              ctx.workbook.comments.getItemByCell(qualified(m)).delete();
              await ctx.sync();
            } catch {
              // Ingen kommentar i cellen.
            }
          }
        }),
      legg: (m) =>
        Excel.run(async (ctx) => {
          if (bruker === "merknader") ctx.workbook.worksheets.getItem(ark).notes.add(celleadresse(m.rad, m.kolonne), m.tekst);
          else ctx.workbook.comments.add(qualified(m), m.tekst);
          await ctx.sync();
        }),
    });
  }

  vedMarkeringEndret(lytter: () => void): Promise<() => void> {
    const hendelse = Office.EventType.DocumentSelectionChanged;
    return new Promise((ok, feil) => {
      Office.context.document.addHandlerAsync(hendelse, lytter, (r) => {
        if (r.status !== Office.AsyncResultStatus.Succeeded) {
          feil(new Error(r.error.message));
          return;
        }
        ok(() => {
          Office.context.document.removeHandlerAsync(hendelse, { handler: lytter });
        });
      });
    });
  }

  settInnKolonner(ark: string, kolonne: number, antall: number): Promise<void> {
    return Excel.run(async (ctx) => {
      const a = ctx.workbook.worksheets.getItem(ark);
      a.getRange(`${celleadresse(0, kolonne).replace(/\d+$/, "")}:${celleadresse(0, kolonne + antall - 1).replace(/\d+$/, "")}`).insert(
        Excel.InsertShiftDirection.right,
      );
      await ctx.sync();
    });
  }

  merk(ark: string, celler: readonly { rad: number; kolonne: number }[]): Promise<void> {
    return Excel.run(async (ctx) => {
      const a = ctx.workbook.worksheets.getItem(ark);
      let i = 0;
      for (const { rad, kolonne } of celler) {
        a.getRange(celleadresse(rad, kolonne)).format.fill.color = MERKEFARGE;
        if (++i % 500 === 0) await ctx.sync();
      }
      await ctx.sync();
    });
  }

  nyttArk(onsketNavn: string): Promise<string> {
    return Excel.run(async (ctx) => {
      const ark = ctx.workbook.worksheets;
      ark.load("items/name");
      await ctx.sync();
      const brukt = new Set(ark.items.map((a) => a.name.toLowerCase()));
      const navn = unikt(onsketNavn, (n) => brukt.has(n.toLowerCase()));
      ark.add(navn);
      await ctx.sync();
      return navn;
    });
  }

  aktiverArk(ark: string): Promise<void> {
    return Excel.run(async (ctx) => {
      ctx.workbook.worksheets.getItem(ark).activate();
      await ctx.sync();
    });
  }

  lagTabell(omrade: Omrade, navn: string): Promise<TabellInfo> {
    return Excel.run(async (ctx) => {
      const ark = ctx.workbook.worksheets.getItem(omrade.ark);
      const tabell = ark.tables.add(ark.getRange(adresse(omrade)), true);
      tabell.name = navn;
      tabell.getRange().format.autofitColumns();
      await ctx.sync();
      return tabellInfo(ctx, tabell);
    });
  }

  aktivTabell(): Promise<TabellInfo | null> {
    return Excel.run(async (ctx) => {
      const tabeller = ctx.workbook.getActiveCell().getTables(false);
      tabeller.load("items/id");
      await ctx.sync();
      const forste = tabeller.items[0];
      return forste ? tabellInfo(ctx, forste) : null;
    });
  }

  fjernTabell(id: string): Promise<void> {
    return Excel.run(async (ctx) => {
      const tabell = ctx.workbook.tables.getItem(id);
      const omrade = tabell.convertToRange();
      omrade.clear(Excel.ClearApplyTo.all);
      await ctx.sync();
    });
  }

  tabellnavnFinnes(navn: string): Promise<boolean> {
    return Excel.run(async (ctx) => {
      const t = ctx.workbook.tables.getItemOrNullObject(navn);
      await ctx.sync();
      return !t.isNullObject;
    });
  }

  // Metadata lagres i arbeidsbokens innstillinger for tillegget (Excel.SettingCollection): de følger
  // med filen, synes ikke i cellene og kan bare leses av tillegget.
  lagreMetadata(tabellId: string, metadata: TabellMetadata): Promise<void> {
    return Excel.run(async (ctx) => {
      ctx.workbook.settings.add(metadataNokkel(tabellId), JSON.stringify(metadata));
      await ctx.sync();
    });
  }

  lesMetadata(tabellId: string): Promise<TabellMetadata | null> {
    return Excel.run(async (ctx) => {
      const s = ctx.workbook.settings.getItemOrNullObject(metadataNokkel(tabellId));
      s.load("value");
      await ctx.sync();
      return s.isNullObject ? null : tolkMetadata(s.value);
    });
  }

  slettMetadata(tabellId: string): Promise<void> {
    return Excel.run(async (ctx) => {
      const s = ctx.workbook.settings.getItemOrNullObject(metadataNokkel(tabellId));
      await ctx.sync();
      if (!s.isNullObject) s.delete();
      await ctx.sync();
    });
  }
}
