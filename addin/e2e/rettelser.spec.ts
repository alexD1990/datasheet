// Rettelser etter test i ekte Excel (2026-12-11): overskrifter, advarsler om tabellen og høyreklikkmenyen.
import { expect, test } from "@playwright/test";
import { celle, envVerdi, fyll, loggInn, marker, orgnrMedKontoer, personFnr } from "./hjelp";

test("oppgaveruten husker valgt berikelse per nøkkeltype, og utlogging glemmer den", async ({ page: side }) => {
  await loggInn(side, "saksbehandler", "TEST_SAKSBEHANDLER_PASSORD");
  const rute = side.getByRole("complementary", { name: "Oppgaverute" });
  const melding = side.getByTestId("melding");
  const { ett } = orgnrMedKontoer();
  const ANDRE = "Virksomhet fra organisasjonsnummer";
  const meny = async (): Promise<void> => {
    await side.evaluate(() => (window as unknown as { datasheetMeny: () => Promise<void> }).datasheetMeny());
  };
  await rute.getByLabel("Formål eller saksnummer").fill("Playwright sak 15");
  await fyll(side, "A1", [["orgnr"], [ett]]);
  await fyll(side, "F1", [["Notat"], ["noe annet"]]);

  // Uten husket valg og med flere berikelser: «Velg berikelse».
  await marker(side, "A1:A2");
  await meny();
  await expect(melding).toContainText("Velg berikelse");
  await expect(celle(side, "B1")).toBeEmpty();

  // Velg den andre, marker noe annet, og marker orgnr på nytt: den andre står valgt.
  const liste = rute.getByLabel("Berikelse");
  await liste.selectOption({ label: ANDRE });
  await marker(side, "F1:F2");
  await expect(rute.getByTestId("markering-info")).toContainText("Fant ingen");
  await marker(side, "A1:A2");
  await expect(rute.getByTestId("markering-info")).toContainText("Fant 1 organisasjonsnummer");
  await expect(liste.locator("option:checked")).toHaveText(ANDRE);

  // Etter at en er kjørt, kjører neste høyreklikk den samme direkte og sier hvilken.
  await rute.getByRole("button", { name: "Berik kolonne" }).click();
  await expect(melding).toContainText(`Beriket med «${ANDRE}»`);
  await expect(celle(side, "B1")).toHaveText("navn");
  await fyll(side, "H1", [["orgnr"], [ett]]);
  await marker(side, "H1:H2");
  await meny();
  await expect(melding).toContainText(`Beriket med «${ANDRE}»`);
  await expect(celle(side, "I1")).toHaveText("navn");

  // Utlogging glemmer valget.
  await rute.getByRole("button", { name: "Logg ut" }).click();
  // Logger inn igjen uten å laste siden på nytt, så regnearket og ruten er de samme.
  const vindu = side.waitForEvent("popup");
  await side.getByRole("button", { name: "Logg inn" }).click();
  const kc = await vindu;
  await kc.locator("#username").fill("saksbehandler");
  await kc.locator("#password").fill(envVerdi("TEST_SAKSBEHANDLER_PASSORD"));
  await kc.locator("#kc-login").click();
  await expect(side.getByTestId("bruker")).toHaveText("Innlogget som saksbehandler");
  await marker(side, "A1:A2");
  await meny();
  await expect(melding).toContainText("Velg berikelse");
});

test("nye kolonner får alltid overskrift: tillegget spør om å sette inn en rad", async ({ page: side }) => {
  await loggInn(side, "saksbehandler", "TEST_SAKSBEHANDLER_PASSORD");
  const rute = side.getByRole("complementary", { name: "Oppgaverute" });
  const [fnr1, fnr2] = personFnr(2);
  if (!fnr1 || !fnr2) throw new Error("fant ikke fødselsnumre i demo-varehuset");
  // Nøklene starter i rad 1, så det finnes ingen ledig rad over dem.
  await fyll(side, "A1", [[fnr1], [fnr2]]);
  await marker(side, "A1:A2");
  await rute.getByRole("tab", { name: "Berik kolonne" }).click();
  await expect(rute.getByTestId("markering-info")).toContainText("Fant 2 fødselsnumre i A1:A2");
  await rute.getByLabel("Formål eller saksnummer").fill("Playwright sak 4");
  await rute.getByRole("button", { name: "Berik kolonne" }).click();
  const dialog = side.getByRole("alertdialog");
  await expect(dialog).toContainText("Sette inn en overskriftsrad?");
  // Standardsvaret er ja: knappen har fokus.
  await expect(dialog.getByRole("button", { name: "Sett inn rad" })).toBeFocused();
  await dialog.getByRole("button", { name: "Sett inn rad" }).click();
  await expect(side.getByTestId("melding")).toContainText("2 med treff");
  await expect(side.getByTestId("melding")).toContainText("Det er satt inn en overskriftsrad");
  // Nøkkelkolonnen får en overskrift i den nye raden (B24), fylt ut på forhånd.
  await expect(celle(side, "A1")).toHaveText("Fødselsnummer");
  await expect(celle(side, "B1")).toHaveText("fornavn");
  await expect(celle(side, "B1")).toHaveAttribute("title", /Kjørings-ID: [0-9a-f-]{36}/);
  await expect(celle(side, "A2")).not.toBeEmpty();
  await expect(celle(side, "B2")).not.toBeEmpty();
  await expect(celle(side, "B3")).not.toBeEmpty();
});

test("«Oppdater» advarer når noe er limt inn under tabellen, og «Berik» advarer om tabellen", async ({ page: side }) => {
  await loggInn(side, "saksbehandler", "TEST_SAKSBEHANDLER_PASSORD");
  const rute = side.getByRole("complementary", { name: "Oppgaverute" });
  await rute.getByLabel("Spørring").selectOption({ label: "Virksomheter stiftet i en periode" });
  await rute.getByLabel("Stiftet fra og med *").fill("01.01.2000");
  await rute.getByLabel("Stiftet til og med *").fill("31.12.2005");
  await rute.getByLabel("Formål eller saksnummer").fill("Playwright sak 5");
  await rute.getByRole("button", { name: "Hent data" }).click();
  await expect(side.getByTestId("melding")).toContainText("rader til arket");
  const rader = await side.evaluate(() => {
    type T = { omrade: { rader: number } };
    const x = (window as unknown as { datasheetExcel: { tabeller: Map<string, T> } }).datasheetExcel;
    return [...x.tabeller.values()][0]?.omrade.rader ?? 0;
  });
  // Innliming rett under tabellen utvider den (som i Excel).
  await fyll(side, `A${String(rader + 1)}`, [["Mitt notat"]]);
  await side.locator('[data-celle="A2"]').click();
  await rute.getByRole("tab", { name: "Oppdater" }).click();
  await rute.getByRole("button", { name: "Oppdater tabellen" }).click();
  await expect(side.getByRole("alertdialog")).toContainText("Tabellen er endret siden den ble hentet");
  await expect(side.getByRole("alertdialog")).toContainText("blir slettet");
  await side.getByRole("button", { name: "Avbryt" }).click();
  await expect(side.getByTestId("melding")).toContainText("Ikke oppdatert");
  await expect(side.getByTestId("melding").getByTestId("kjoring-id")).toHaveCount(0);
  await expect(celle(side, `A${String(rader + 1)}`)).toHaveText("Mitt notat");

  // «Berik kolonne» på en markering inne i tabellen: advarsel om at «Oppdater» overskriver.
  await side.locator('[data-celle="A2"]').click();
  await rute.getByRole("tab", { name: "Berik kolonne" }).click();
  await expect(rute.getByTestId("markering-advarsel")).toContainText("hentet med Datasheet");
  await expect(rute.getByTestId("markering-advarsel")).toContainText("«Oppdater» erstatter hele tabellen");

  // Svarer brukeren ja, erstattes tabellen, og det som ble limt inn, er borte.
  await rute.getByRole("tab", { name: "Oppdater" }).click();
  await rute.getByRole("button", { name: "Oppdater tabellen" }).click();
  await side.getByRole("button", { name: "Erstatt tabellen" }).click();
  await side.getByRole("button", { name: "Bruk samme formål" }).click();
  await expect(side.getByTestId("melding")).toContainText("Tabellen er oppdatert");
  await expect(celle(side, `A${String(rader + 1)}`)).toBeEmpty();
});

test("høyreklikk «Berik kolonne» kjører berikelsen, eller sier hva som mangler", async ({ page: side }) => {
  await loggInn(side, "saksbehandler", "TEST_SAKSBEHANDLER_PASSORD");
  const rute = side.getByRole("complementary", { name: "Oppgaverute" });
  const melding = side.getByTestId("melding");
  const [fnr] = personFnr(1);
  if (!fnr) throw new Error("fant ikke fødselsnummer i demo-varehuset");
  await fyll(side, "A1", [["Fødselsnummer"], [fnr]]);
  const meny = async (): Promise<void> => {
    await side.evaluate(() => (window as unknown as { datasheetMeny: () => Promise<void> }).datasheetMeny());
  };

  // Ingen nøkler markert: en melding i ruten, ikke stillhet.
  await marker(side, "E9");
  await meny();
  await expect(melding).toContainText("Ingen nøkler");
  await expect(rute.getByRole("tab", { name: "Berik kolonne" })).toHaveAttribute("aria-selected", "true");

  // Mangler formål: fanen «Berik kolonne» står klar med markeringen, og feltet er synlig og i fokus.
  await marker(side, "A1:A2");
  await meny();
  await expect(melding).toContainText("Formål mangler");
  await expect(rute.getByTestId("markering-info")).toContainText("Fant 1 fødselsnummer i A1:A2");
  await expect(rute.getByLabel("Berikelse")).toHaveValue(/\d+/);
  await expect(rute.getByLabel("Formål eller saksnummer")).toBeFocused();
  await expect(celle(side, "B1")).toBeEmpty();

  // Med formål kjøres berikelsen med en gang, og kjøringen står i svaret.
  await rute.getByLabel("Formål eller saksnummer").fill("Playwright sak 6");
  await meny();
  await expect(melding).toContainText("1 med treff");
  await expect(melding.getByTestId("kjoring-id")).toContainText(/Kjørings-ID: [0-9a-f-]{36}/);
  await expect(celle(side, "B1")).toHaveText("fornavn");
  await expect(celle(side, "B2")).not.toBeEmpty();
});

test("berik på nytt etter at de nye kolonnene er tømt: merknaden får den nye kjørings-ID-en", async ({ page: side }) => {
  await loggInn(side, "saksbehandler", "TEST_SAKSBEHANDLER_PASSORD");
  const rute = side.getByRole("complementary", { name: "Oppgaverute" });
  const melding = side.getByTestId("melding");
  const { ett } = orgnrMedKontoer();
  await rute.getByLabel("Formål eller saksnummer").fill("Playwright sak 16");
  await fyll(side, "A1", [["orgnr"], [ett]]);
  await marker(side, "A1:A2");
  await rute.getByRole("tab", { name: "Berik kolonne" }).click();
  await expect(rute.getByTestId("markering-info")).toContainText("Fant 1 organisasjonsnummer");
  await rute.getByLabel("Berikelse").selectOption({ label: "Virksomhet fra organisasjonsnummer" });
  const kjorId = async (): Promise<string> => {
    const tittel = (await celle(side, "B1").getAttribute("title")) ?? "";
    return /Kjørings-ID: ([0-9a-f-]{36})/.exec(tittel)?.[1] ?? "";
  };

  await rute.getByRole("button", { name: "Berik kolonne" }).click();
  await expect(melding).toContainText("Kolonnen er beriket");
  const forste = await kjorId();
  expect(forste).not.toBe("");

  // Som å markere B til E og trykke Delete: innholdet går, merknadene blir (som i Excel).
  await fyll(side, "B1", [["", "", "", ""], ["", "", "", ""]]);
  await expect(celle(side, "B1")).toBeEmpty();
  await expect(celle(side, "B1")).toHaveAttribute("title", /Kjørings-ID: /);

  await marker(side, "A1:A2");
  await expect(rute.getByTestId("markering-info")).toContainText("Fant 1 organisasjonsnummer");
  await rute.getByRole("button", { name: "Berik kolonne" }).click();
  await expect(melding).toContainText("Kolonnen er beriket");
  await expect(melding).not.toContainText("merknad");
  await expect(celle(side, "B1")).toHaveText("navn");
  const andre = await kjorId();
  expect(andre).not.toBe("");
  expect(andre).not.toBe(forste);
});
