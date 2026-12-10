// Ende-til-ende i nettleservarianten mot compose: Keycloak, ekte API og demo-varehuset.
import { expect, test } from "@playwright/test";
import { celle, fyll, loggInn, marker, orgnrMedKontoer, personFnr } from "./hjelp";

// Excel tillater høyst 31 tegn i et arknavn.
const ARK = "Virksomheter stiftet i en perio";

test("saksbehandler henter data, beriker fødselsnumre og oppdaterer tabellen", async ({ page: side }) => {
  await loggInn(side, "saksbehandler", "TEST_SAKSBEHANDLER_PASSORD");
  const rute = side.getByRole("complementary", { name: "Oppgaverute" });
  const melding = side.getByTestId("melding");

  // --- Hent data med parameterskjema ---
  await rute.getByLabel("Spørring").selectOption({ label: "Virksomheter stiftet i en periode" });
  await rute.getByLabel("Stiftet fra og med *").fill("01.01.2000");
  await rute.getByLabel("Stiftet til og med *").fill("31.12.2025");
  await rute.getByLabel("F.eks. AS, ENK, ANS eller SA").fill("AS");
  await rute.getByLabel("Formål eller saksnummer").fill("Playwright sak 1");
  await rute.getByRole("button", { name: "Hent data" }).click();
  await expect(melding).toContainText(`rader til arket «${ARK}»`);
  await expect(melding.getByTestId("kjoring-id")).toContainText(/Kjørings-ID: [0-9a-f-]{36}/);
  await expect(side.getByRole("tab", { name: ARK })).toHaveAttribute("aria-selected", "true");
  await expect(celle(side, "A1")).toHaveText("orgnr");
  await expect(celle(side, "C2")).toHaveText("AS");
  const forsteKjoring = await melding.getByTestId("kjoring-id").textContent();

  // --- Berik en kolonne med fødselsnumre: en ugyldig nøkkel og en tom celle ---
  await side.getByRole("tab", { name: "Ark1" }).click();
  const [fnr1, fnr2] = personFnr(2);
  if (!fnr1 || !fnr2) throw new Error("fant ikke fødselsnumre i demo-varehuset");
  await fyll(side, "A1", [["Fødselsnummer"], [fnr1], [""], [`${fnr2.slice(0, 6)} ${fnr2.slice(6)}`], ["12345678901"]]);
  await marker(side, "A1:A5");
  await rute.getByRole("tab", { name: "Berik kolonne" }).click();
  await rute.getByRole("button", { name: "Bruk markeringen" }).click();
  await expect(rute.getByTestId("markering-info")).toContainText("Fant 2 fødselsnumre i A1:A5, første rad er overskrift, 1 tomme celler hoppes over, 1 ser ugyldige ut");
  await expect(rute.getByLabel("Berikelse")).toHaveValue(/\d+/);
  await expect(rute.getByLabel("Berikelse").locator("option")).toHaveText(["Person fra fødselsnummer"]);
  await rute.getByRole("button", { name: "Berik kolonne" }).click();
  await expect(melding).toContainText("2 med treff");
  await expect(melding).toContainText("1 ugyldige");
  await expect(celle(side, "B1")).toHaveText("fornavn");
  await expect(celle(side, "B2")).not.toBeEmpty();
  await expect(celle(side, "B3")).toBeEmpty();
  await expect(celle(side, "B4")).not.toBeEmpty();
  // Nøklene er uendret. Som i Excel er den ledende nullen borte, og berikelsen virker likevel.
  await expect(celle(side, "A2")).toHaveText(String(Number(fnr1)));
  // Statuskolonnen: ugyldig nøkkel merket med grunnen.
  const status = await side.evaluate(() => {
    const x = (window as unknown as { datasheetExcel: { finnArk: (n: string) => { verdi: (r: number, k: number) => unknown; hent: (r: number, k: number) => { merket: boolean } | undefined; storrelse: () => { kolonner: number } } } }).datasheetExcel;
    const ark = x.finnArk("Ark1");
    const k = ark.storrelse().kolonner - 1;
    return { overskrift: ark.verdi(0, k), ugyldig: ark.verdi(4, k), merket: ark.hent(4, k)?.merket ?? false, tom: ark.verdi(2, k) };
  });
  expect(status).toEqual({ overskrift: "Datasheet-status", ugyldig: "Ugyldig: ugyldig dato", merket: true, tom: null });

  // Berik på nytt: kolonnene til høyre er ikke tomme, så brukeren må bekrefte, og ingenting overskrives.
  await rute.getByRole("button", { name: "Bruk markeringen" }).click();
  await rute.getByRole("button", { name: "Berik kolonne" }).click();
  await expect(side.getByRole("alertdialog")).toContainText("Det står allerede data");
  await side.getByRole("button", { name: "Avbryt" }).click();
  await expect(melding).toContainText("Ingenting er endret");
  await expect(celle(side, "B1")).toHaveText("fornavn");

  // --- Oppdater den hentede tabellen ---
  await side.getByRole("tab", { name: ARK }).click();
  await side.locator('[data-celle="B3"]').click();
  await rute.getByRole("tab", { name: "Oppdater" }).click();
  await expect(rute.getByTestId("tabell-info")).toContainText("«Virksomheter stiftet i en periode», hentet");
  await rute.getByRole("button", { name: "Oppdater tabellen" }).click();
  await expect(side.getByRole("alertdialog")).toContainText("Bruke samme formål som sist: «Playwright sak 1»?");
  await side.getByRole("button", { name: "Bruk samme formål" }).click();
  await expect(melding).toContainText("Tabellen er oppdatert");
  await expect(melding.getByTestId("kjoring-id")).not.toHaveText(forsteKjoring ?? "");
  await expect(celle(side, "A1")).toHaveText("orgnr");
  await expect(celle(side, "C2")).toHaveText("AS");
});

test("flere treff per nøkkel fyller ingen verdier (B19)", async ({ page: side }) => {
  await loggInn(side, "saksbehandler", "TEST_SAKSBEHANDLER_PASSORD");
  const rute = side.getByRole("complementary", { name: "Oppgaverute" });
  const { ett, flere, antall } = orgnrMedKontoer();
  await fyll(side, "A1", [["Organisasjonsnummer"], [ett], [flere]]);
  await marker(side, "A1:A3");
  await rute.getByRole("tab", { name: "Berik kolonne" }).click();
  await rute.getByRole("button", { name: "Bruk markeringen" }).click();
  await expect(rute.getByLabel("Berikelse").locator("option")).toHaveText(["Kontoer for organisasjonsnummer"]);
  await rute.getByLabel("Formål eller saksnummer").fill("Playwright sak 2");
  await rute.getByRole("button", { name: "Berik kolonne" }).click();
  await expect(side.getByTestId("melding")).toContainText("1 med flere treff");
  await expect(celle(side, "B1")).toHaveText("kontonummer");
  await expect(celle(side, "B2")).not.toBeEmpty();
  await expect(celle(side, "B3")).toBeEmpty();
  await expect(celle(side, "C3")).toBeEmpty();
  const status = await side.evaluate(() => {
    const x = (window as unknown as { datasheetExcel: { finnArk: (n: string) => { verdi: (r: number, k: number) => unknown; storrelse: () => { kolonner: number } } } }).datasheetExcel;
    const ark = x.finnArk("Ark1");
    const k = ark.storrelse().kolonner - 1;
    return [ark.verdi(1, k), ark.verdi(2, k)];
  });
  expect(status).toEqual([null, `${String(antall)} treff – bruk Hent data`]);
});

test("manglende formål blir stoppet", async ({ page: side }) => {
  await loggInn(side, "saksbehandler", "TEST_SAKSBEHANDLER_PASSORD");
  const rute = side.getByRole("complementary", { name: "Oppgaverute" });
  await rute.getByLabel("Formål eller saksnummer").fill("");
  const [fnr] = personFnr(1);
  await fyll(side, "A1", [[fnr ?? ""]]);
  await marker(side, "A1");
  await rute.getByRole("tab", { name: "Berik kolonne" }).click();
  await rute.getByRole("button", { name: "Bruk markeringen" }).click();
  await rute.getByRole("button", { name: "Berik kolonne" }).click();
  await expect(side.getByTestId("melding")).toContainText("Formål mangler");
  await expect(rute.locator("#formaal-feil")).toHaveText("Formål eller saksnummer må fylles ut for denne spørringen.");
  await expect(celle(side, "B1")).toBeEmpty();
});

test("analytiker ser ikke spørringene til saksbehandlerne", async ({ page: side }) => {
  await loggInn(side, "analytiker", "TEST_ANALYTIKER_PASSORD");
  await expect(side.getByTestId("melding")).toContainText("Du har ikke tilgang til noen spørringer");
  await expect(side.getByLabel("Spørring").locator("option")).toHaveCount(0);
});
