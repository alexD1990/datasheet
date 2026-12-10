// ExcelFlate med Office.js (ekte Excel). Krever ExcelApi 1.9 (getTables, settings, insert).
// Kan ikke kjøres uten Excel; se docs/fremdrift.md, «Det Alex må gjøre».
import { celleadresse } from "../bolker";
import {
  metadataNokkel,
  tolkMetadata,
  type Celleverdi,
  type ExcelFlate,
  type Markering,
  type Omrade,
  type TabellInfo,
  type TabellMetadata,
} from "./flate";
import { unikt } from "./skriv";

const MERKEFARGE = "#FDE2E1";

function adresse(o: Omrade): string {
  return `${celleadresse(o.rad, o.kolonne)}:${celleadresse(o.rad + o.rader - 1, o.kolonne + o.kolonner - 1)}`;
}

function fraOffice(v: unknown): Celleverdi {
  if (v === "" || v === undefined || v === null) return null;
  if (typeof v === "string" || typeof v === "number" || typeof v === "boolean") return v;
  return String(v as string);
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

  lesOmrade(o: Omrade): Promise<Celleverdi[][]> {
    return Excel.run(async (ctx) => {
      const r = ctx.workbook.worksheets.getItem(o.ark).getRange(adresse(o));
      r.load("values");
      await ctx.sync();
      return (r.values as unknown[][]).map((rad) => rad.map(fraOffice));
    });
  }

  skrivBolk(ark: string, rad: number, kolonne: number, verdier: Celleverdi[][], tekst: boolean[]): Promise<void> {
    if (verdier.length === 0) return Promise.resolve();
    return Excel.run(async (ctx) => {
      const bredde = verdier[0]?.length ?? 0;
      const r = ctx.workbook.worksheets.getItem(ark).getRange(adresse({ ark, rad, kolonne, rader: verdier.length, kolonner: bredde }));
      // Tekstformat først, så Excel ikke tolker nøkler og koder som tall eller datoer.
      r.numberFormat = verdier.map(() => tekst.map((t) => (t ? "@" : "General")));
      r.values = verdier.map((rad) => rad.map((v) => (v === null ? "" : v)));
      await ctx.sync();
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
