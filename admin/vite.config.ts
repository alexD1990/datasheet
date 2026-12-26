/// <reference types="vitest/config" />
// Vite: bygger admin-web til dist/, som API-bildet serverer under /admin/ (B5).
//
// Påloggingen er den samme koden som i Excel-tillegget, importert direkte fra addin/src
// (aliaset @tillegg), ikke kopiert. @azure/msal-browser hentes fra admin/node_modules, så
// bygget ikke trenger tilleggets node_modules.
import { resolve } from "node:path";
import { defineConfig } from "vite";

const rot = import.meta.dirname;

export default defineConfig({
  base: "./",
  resolve: {
    alias: {
      "@tillegg": resolve(rot, "../addin/src"),
      "@azure/msal-browser/redirect-bridge": resolve(rot, "node_modules/@azure/msal-browser/dist/redirect_bridge/index.mjs"),
      "@azure/msal-browser": resolve(rot, "node_modules/@azure/msal-browser"),
    },
  },
  build: {
    outDir: "dist",
    emptyOutDir: true,
    // Ingen eksterne ressurser: alt pakkes med, også CodeMirror.
    assetsInlineLimit: 0,
    rolldownOptions: {
      input: {
        index: resolve(rot, "index.html"),
        palogging: resolve(rot, "palogging.html"),
      },
    },
  },
  server: {
    port: 3100,
    strictPort: true,
    host: "localhost",
    fs: { allow: [resolve(rot, "..")] },
    // I utvikling: API-et (og /admin/oppsett.json) fra compose.
    proxy: { "/api": "http://localhost:8000", "/admin/oppsett.json": "http://localhost:8000" },
  },
  test: {
    include: ["tests/**/*.test.ts"],
    environment: "node",
  },
});
