// Hjelpere for Playwright: passord fra deploy/.env (eller .env.example), fnr fra demo-varehuset.
import { execFileSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { resolve } from "node:path";
import { expect, type Page } from "@playwright/test";

const DEPLOY = resolve(import.meta.dirname, "../../deploy");

export function envVerdi(navn: string): string {
  const fil = existsSync(`${DEPLOY}/.env`) ? `${DEPLOY}/.env` : `${DEPLOY}/.env.example`;
  const linje = readFileSync(fil, "utf8").split("\n").reverse().find((l) => l.startsWith(`${navn}=`));
  if (!linje) throw new Error(`${navn} mangler i ${fil}`);
  return linje.slice(navn.length + 1).trim();
}

/** Kjører en fast SQL-setning i demo-varehuset (bare testdata, ingen brukerdata i SQL-en). */
function varehus(sql: string): string[] {
  const env = existsSync(`${DEPLOY}/.env`) ? `${DEPLOY}/.env` : `${DEPLOY}/.env.example`;
  const ut = execFileSync(
    "docker",
    ["compose", "-f", `${DEPLOY}/docker-compose.yml`, "--env-file", env, "exec", "-T", "varehus", "psql", "-U", "varehus", "-d", "varehus", "-tAc", sql],
    { encoding: "utf8" },
  );
  return ut.split("\n").map((s) => s.trim()).filter(Boolean);
}

export function personFnr(antall: number): string[] {
  return varehus(`SELECT fnr FROM datasheet.person ORDER BY fnr LIMIT ${String(antall)}`);
}

/** Et orgnr med akkurat én konto og et med flere, med antallet. */
export function orgnrMedKontoer(): { ett: string; flere: string; antall: number } {
  const linjer = varehus(
    "(SELECT eier_orgnr, count(*) FROM datasheet.konto_eier WHERE eier_orgnr IS NOT NULL GROUP BY 1 HAVING count(*) = 1 ORDER BY 1 LIMIT 1) " +
      "UNION ALL (SELECT eier_orgnr, count(*) FROM datasheet.konto_eier WHERE eier_orgnr IS NOT NULL GROUP BY 1 HAVING count(*) > 1 ORDER BY 1 LIMIT 1)",
  ).map((l) => l.split("|"));
  const [ett, flere] = linjer;
  if (!ett?.[0] || !flere?.[0] || !flere[1]) throw new Error("fant ikke orgnr med kontoer i demo-varehuset");
  return { ett: ett[0], flere: flere[0], antall: Number(flere[1]) };
}

/** Logger inn i nettleservarianten gjennom Keycloak-vinduet. */
export async function loggInn(side: Page, bruker: "saksbehandler" | "analytiker", passordVariabel: string): Promise<void> {
  await side.goto("/nettleser.html");
  const vindu = side.waitForEvent("popup");
  await side.getByRole("button", { name: "Logg inn" }).click();
  const kc = await vindu;
  await kc.locator("#username").fill(bruker);
  await kc.locator("#password").fill(envVerdi(passordVariabel));
  await kc.locator("#kc-login").click();
  await expect(side.getByTestId("bruker")).toHaveText(`Innlogget som ${bruker}`);
}

export const celle = (side: Page, adresse: string) => side.locator(`[data-celle="${adresse}"]`);

/** Skriver verdier i det aktive arket fra `start`, én rad per element. */
export async function fyll(side: Page, start: string, rader: string[][]): Promise<void> {
  await marker(side, start);
  const detaljer = side.locator("details.fyll");
  // `open` er en tom streng når den er satt, så sjekk egenskapen i stedet for attributtet.
  if (!(await detaljer.evaluate((d: HTMLDetailsElement) => d.open))) await detaljer.locator("summary").click();
  await side.locator("#fyll-tekst").fill(rader.map((r) => r.join("\t")).join("\n"));
  await side.getByRole("button", { name: "Skriv i arket" }).click();
}

export async function marker(side: Page, adresse: string): Promise<void> {
  await side.locator("#markert").fill(adresse);
  await side.getByRole("button", { name: "Marker", exact: true }).click();
}
