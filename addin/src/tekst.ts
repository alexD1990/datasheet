// Tekster med tall: entall og flertall på norsk bokmål, og visning av verdier (datoer, null).

/** «1 tom celle», «2 tomme celler». Tallet står alltid først. */
export function antall(n: number, entall: string, flertall: string): string {
  return `${String(n)} ${n === 1 ? entall : flertall}`;
}

const ISO_DATO = /^(\d{4})-(\d{2})-(\d{2})$/;
const ISO_TID = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/;

/** En verdi slik brukeren skal se den: «–» for tom, dd.mm.åååå for datoer, ellers teksten. */
export function visVerdi(v: unknown): string {
  if (v === null || v === undefined || v === "") return "–";
  if (Array.isArray(v)) return v.length === 0 ? "–" : v.map(visVerdi).join(", ");
  if (typeof v === "boolean") return v ? "ja" : "nei";
  if (typeof v === "string") {
    const d = ISO_DATO.exec(v);
    if (d) return `${d[3] ?? ""}.${d[2] ?? ""}.${d[1] ?? ""}`;
    const t = ISO_TID.exec(v);
    if (t) return `${t[3] ?? ""}.${t[2] ?? ""}.${t[1] ?? ""} ${t[4] ?? ""}:${t[5] ?? ""}`;
    return v;
  }
  if (typeof v === "number") return String(v);
  return JSON.stringify(v);
}
