// SQL-editoren (CodeMirror 6, pakket med i bygget; ingen nettressurser).
import { sql, PostgreSQL } from "@codemirror/lang-sql";
import { EditorState } from "@codemirror/state";
import { EditorView, basicSetup } from "codemirror";

export interface SqlEditor {
  readonly el: HTMLElement;
  verdi(): string;
  settVerdi(tekst: string): void;
}

export function lagSqlEditor(start: string, skrivebeskyttet = false, vedEndring?: (tekst: string) => void): SqlEditor {
  const el = document.createElement("div");
  el.className = "sql-editor";
  el.dataset.testid = "sql-editor";
  const view = new EditorView({
    parent: el,
    state: EditorState.create({
      doc: start,
      extensions: [
        basicSetup,
        sql({ dialect: PostgreSQL, upperCaseKeywords: true }),
        EditorView.lineWrapping,
        EditorState.readOnly.of(skrivebeskyttet),
        EditorView.editable.of(!skrivebeskyttet),
        EditorView.contentAttributes.of({ "aria-label": "SQL" }),
        EditorView.updateListener.of((u) => {
          if (u.docChanged && vedEndring) vedEndring(u.state.doc.toString());
        }),
      ],
    }),
  });
  return {
    el,
    verdi: () => view.state.doc.toString(),
    settVerdi: (tekst) => {
      view.dispatch({ changes: { from: 0, to: view.state.doc.length, insert: tekst } });
    },
  };
}

/** Navnene på parameterne SQL-en bruker (`:navn`), i rekkefølge, uten `:nokler`. Hopper over
 * tekst i anførselstegn, kommentarer og `::type`-konverteringer. */
export function parameternavn(tekst: string): string[] {
  const navn: string[] = [];
  const re = /'(?:[^']|'')*'|"(?:[^"]|"")*"|--[^\n]*|\/\*[\s\S]*?\*\/|::|:([a-z][a-z0-9_]*)/gi;
  for (const m of tekst.matchAll(re)) {
    const n = m[1]?.toLowerCase();
    if (n && n !== "nokler" && !navn.includes(n)) navn.push(n);
  }
  return navn;
}
