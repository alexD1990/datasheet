// Hjelpere for porttesten: passord fra deploy/.env (eller .env.example), tokens med
// passordinnlogging (klienten datasheet-roykttest), og testdata fra demo-varehuset.
import { execFileSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { resolve } from "node:path";
import { type Browser, expect, type Page } from "@playwright/test";

const DEPLOY = resolve(import.meta.dirname, "../../deploy");
const ENV = existsSync(`${DEPLOY}/.env`) ? `${DEPLOY}/.env` : `${DEPLOY}/.env.example`;
export const API = "http://localhost:8000";
const KEYCLOAK = "http://localhost:8080/realms/datasheet";

export type Testbruker = "saksbehandler" | "analytiker" | "dataansvarlig";

export function envVerdi(navn: string): string {
  const linje = readFileSync(ENV, "utf8").split("\n").reverse().find((l) => l.startsWith(`${navn}=`));
  if (!linje) throw new Error(`${navn} mangler i ${ENV}`);
  return linje.slice(navn.length + 1).trim();
}

const passord = (b: Testbruker): string => envVerdi(`TEST_${b.toUpperCase()}_PASSORD`);

/** Tilgangstoken for en testbruker, som i røyktesten. */
export async function token(b: Testbruker): Promise<string> {
  const svar = await fetch(`${KEYCLOAK}/protocol/openid-connect/token`, {
    method: "POST",
    body: new URLSearchParams({ grant_type: "password", client_id: "datasheet-roykttest", username: b, password: passord(b), scope: "openid" }),
  });
  if (!svar.ok) throw new Error(`fikk ikke token for ${b}: ${String(svar.status)}`);
  return ((await svar.json()) as { access_token: string }).access_token;
}

export async function api(b: Testbruker, metode: string, sti: string, innhold?: unknown): Promise<{ status: number; data: unknown }> {
  const svar = await fetch(`${API}/api/v1${sti}`, {
    method: metode,
    headers: { Authorization: `Bearer ${await token(b)}`, ...(innhold === undefined ? {} : { "Content-Type": "application/json" }) },
    ...(innhold === undefined ? {} : { body: JSON.stringify(innhold) }),
  });
  return { status: svar.status, data: await svar.json().catch(() => null) };
}

/** Kjører en fast SQL-setning i demo-varehuset (bare testdata, ingen brukerdata i SQL-en). */
export function varehus(sql: string): string[] {
  const ut = execFileSync(
    "docker",
    ["compose", "-f", `${DEPLOY}/docker-compose.yml`, "--env-file", ENV, "exec", "-T", "varehus", "psql", "-U", "varehus", "-d", "varehus", "-tAc", sql],
    { encoding: "utf8" },
  );
  return ut.split("\n").map((s) => s.trim()).filter(Boolean);
}

/** Ny nettleserkontekst (egen Keycloak-økt) innlogget i admin-web som `b`. */
export async function loggInn(browser: Browser, b: Testbruker): Promise<Page> {
  const kontekst = await browser.newContext();
  const side = await kontekst.newPage();
  await side.goto("./");
  const vindu = side.waitForEvent("popup");
  await side.getByRole("button", { name: "Logg inn" }).click();
  const kc = await vindu;
  await kc.locator("#username").fill(b);
  await kc.locator("#password").fill(passord(b));
  await kc.locator("#kc-login").click();
  await expect(side.getByTestId("bruker")).toHaveText(`Innlogget som ${b}`);
  return side;
}

/** Skriver SQL i CodeMirror-editoren (erstatter det som står der). */
export async function skrivSql(side: Page, sql: string): Promise<void> {
  const innhold = side.getByTestId("sql-editor").first().locator(".cm-content");
  await innhold.click();
  await side.keyboard.press("ControlOrMeta+a");
  await side.keyboard.press("Delete");
  await side.keyboard.insertText(sql);
}
