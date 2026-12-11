/// <reference types="vitest/config" />
// Vite: bygger tillegget til dist/ og kjører utviklingsserveren på port 3000.
//
// HTTPS i utvikling: sett DATASHEET_TLS_SERTIFIKAT og DATASHEET_TLS_NOKKEL til stiene til et
// sertifikat Windows stoler på (se docs/fremdrift.md, «Det Alex må gjøre»). Uten dem kjører
// serveren med vanlig HTTP, som Playwright og nettleservarianten bruker.
import { existsSync, readFileSync } from "node:fs";
import { resolve } from "node:path";
import { defineConfig, type Plugin } from "vite";

function https(): { cert: Buffer; key: Buffer } | undefined {
  const sertifikat = process.env.DATASHEET_TLS_SERTIFIKAT;
  const nokkel = process.env.DATASHEET_TLS_NOKKEL;
  if (!sertifikat && !nokkel) return undefined;
  if (!sertifikat || !nokkel) {
    throw new Error("Sett både DATASHEET_TLS_SERTIFIKAT og DATASHEET_TLS_NOKKEL, eller ingen av dem");
  }
  return { cert: readFileSync(sertifikat), key: readFileSync(nokkel) };
}

// Lokalt oppsett i utvikling: finnes addin/oppsett.local.json (ikke i git), serverer utviklingsserveren
// den som /oppsett.json i stedet for public/oppsett.json. Filen leses ved hvert kall, så endringer virker
// straks. Bare i `vite serve`; bygget og addin-web bruker aldri den. Sett DATASHEET_LOKALT_OPPSETT=0 for
// å se bort fra filen (Playwright gjør det, så testene alltid går mot Keycloak).
const LOKALT_OPPSETT = resolve(import.meta.dirname, "oppsett.local.json");

function lokaltOppsett(): Plugin {
  return {
    name: "datasheet-lokalt-oppsett",
    apply: "serve",
    configureServer(server) {
      if (process.env.DATASHEET_LOKALT_OPPSETT === "0" || !existsSync(LOKALT_OPPSETT)) return;
      server.config.logger.info("  Lokalt oppsett: addin/oppsett.local.json serveres som /oppsett.json");
      server.middlewares.use((req, res, next) => {
        if (req.url?.split("?")[0] !== "/oppsett.json" || !existsSync(LOKALT_OPPSETT)) {
          next();
          return;
        }
        res.setHeader("Content-Type", "application/json");
        res.setHeader("Cache-Control", "no-store");
        res.end(readFileSync(LOKALT_OPPSETT));
      });
    },
  };
}

// I addin-web-bildet bygges tillegget uten nettleservarianten (DATASHEET_UTEN_NETTLESER=1).
const utenNettleser = process.env.DATASHEET_UTEN_NETTLESER === "1";

export default defineConfig(({ command }) => {
  const tls = command === "serve" ? https() : undefined;
  return {
  // Relative stier, så addin-web også kan serveres under en understi hos kunden.
  base: "./",
  plugins: [lokaltOppsett()],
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
