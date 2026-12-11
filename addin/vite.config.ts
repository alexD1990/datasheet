/// <reference types="vitest/config" />
// Vite: bygger tillegget til dist/ og kjører utviklingsserveren på port 3000.
//
// HTTPS i utvikling: sett DATASHEET_TLS_SERTIFIKAT og DATASHEET_TLS_NOKKEL til stiene til et
// sertifikat Windows stoler på (se docs/fremdrift.md, «Det Alex må gjøre»). Uten dem kjører
// serveren med vanlig HTTP, som Playwright og nettleservarianten bruker.
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { defineConfig } from "vite";

function https(): { cert: Buffer; key: Buffer } | undefined {
  const sertifikat = process.env.DATASHEET_TLS_SERTIFIKAT;
  const nokkel = process.env.DATASHEET_TLS_NOKKEL;
  if (!sertifikat && !nokkel) return undefined;
  if (!sertifikat || !nokkel) {
    throw new Error("Sett både DATASHEET_TLS_SERTIFIKAT og DATASHEET_TLS_NOKKEL, eller ingen av dem");
  }
  return { cert: readFileSync(sertifikat), key: readFileSync(nokkel) };
}

// I addin-web-bildet bygges tillegget uten nettleservarianten (DATASHEET_UTEN_NETTLESER=1).
const utenNettleser = process.env.DATASHEET_UTEN_NETTLESER === "1";

export default defineConfig(({ command }) => {
  const tls = command === "serve" ? https() : undefined;
  return {
  // Relative stier, så addin-web også kan serveres under en understi hos kunden.
  base: "./",
  build: {
    outDir: "dist",
    emptyOutDir: true,
    // Ingen eksterne ressurser: alt pakkes med, unntatt office.js (se taskpane.html).
    assetsInlineLimit: 0,
    rolldownOptions: {
      input: {
        taskpane: resolve(import.meta.dirname, "taskpane.html"),
        palogging: resolve(import.meta.dirname, "palogging.html"),
        ...(utenNettleser ? {} : { nettleser: resolve(import.meta.dirname, "nettleser.html") }),
      },
    },
  },
  server: {
    port: 3000,
    strictPort: true,
    host: "localhost",
    ...(tls ? { https: tls } : {}),
  },
  preview: { port: 3000, strictPort: true, host: "localhost" },
  test: {
    include: ["tests/**/*.test.ts"],
    environment: "node",
  },
  };
});
