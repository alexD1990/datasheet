// ESLint for admin-web: anbefalte regler og typekontroll fra typescript-eslint.
import js from "@eslint/js";
import globals from "globals";
import { defineConfig } from "eslint/config";
import tseslint from "typescript-eslint";

export default defineConfig(
  { ignores: ["dist/", "node_modules/", "test-results/", "playwright-report/"] },
  js.configs.recommended,
  tseslint.configs.strictTypeChecked,
  {
    languageOptions: {
      globals: { ...globals.browser },
      parserOptions: {
        projectService: { allowDefaultProject: ["eslint.config.js", "scripts/*.mjs"] },
        tsconfigRootDir: import.meta.dirname,
      },
    },
    rules: {
      "@typescript-eslint/restrict-template-expressions": ["error", { allowNumber: true }],
      "no-restricted-globals": ["error", { name: "confirm", message: "bruk bekreft() i admin-web" }, { name: "alert", message: "bruk meldingsfeltet" }],
    },
  },
  {
    files: ["scripts/**", "*.config.ts", "e2e/**", "eslint.config.js"],
    languageOptions: { globals: { ...globals.node } },
  },
);
