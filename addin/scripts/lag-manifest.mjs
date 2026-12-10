// Lager manifest.xml fra manifest/manifest.mal.xml med adressen til addin-web.
//
//   DATASHEET_ADDIN_URL=https://addin.kunde.no npm run manifest   # skriver dist/manifest.xml
//   node scripts/lag-manifest.mjs https://localhost:3000 ut.xml
//
// Office krever https (unntatt localhost i utvikling). Adressen settes her eller ved utrulling,
// aldri i koden, fordi hver kunde har sin egen.
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";

const rot = resolve(import.meta.dirname, "..");
const adresse = (process.argv[2] ?? process.env.DATASHEET_ADDIN_URL ?? "").replace(/\/+$/, "");
const ut = resolve(rot, process.argv[3] ?? "dist/manifest.xml");

let url;
try {
  url = new URL(adresse);
} catch {
  console.error("Oppgi adressen til addin-web: DATASHEET_ADDIN_URL=https://... npm run manifest");
  process.exit(1);
}
if (url.protocol !== "https:" && url.hostname !== "localhost") {
  console.error(`Adressen må bruke https: ${adresse}`);
  process.exit(1);
}
if (url.pathname !== "/" || url.search || url.hash) {
  console.error(`Bruk bare opphavet (https://vert[:port]), ikke sti: ${adresse}`);
  process.exit(1);
}

const mal = readFileSync(resolve(rot, "manifest/manifest.mal.xml"), "utf8");
const manifest = mal.replaceAll("${DATASHEET_ADDIN_URL}", url.origin);
if (manifest.includes("${")) {
  console.error("Malen har plassholdere som ikke ble byttet");
  process.exit(1);
}
mkdirSync(dirname(ut), { recursive: true });
writeFileSync(ut, manifest);
console.log(`Skrev ${ut} for ${url.origin}`);
