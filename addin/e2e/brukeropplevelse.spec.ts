// Rettelser etter test i ekte Excel, runde 2 (2026-12-11): meldinger, automatisk lesing av markeringen,
// formålsfeltet, overskrift på nøkkelkolonnen og statuskolonnen.
import { expect, test } from "@playwright/test";
import { celle, fyll, loggInn, marker, personFnr } from "./hjelp";

const SAKSBEHANDLER = ["saksbehandler", "TEST_SAKSBEHANDLER_PASSORD"] as const;

test("gamle meldinger skjules ved fanebytte og ny markering, men ikke mens et spørsmål venter", async ({ page: side }) => {
  await loggInn(side, ...SAKSBEHANDLER);
  const rute = side.getByRole("complementary", { name: "Oppgaverute" });
  const melding = side.getByTestId("melding");

  await rute.getByLabel("Spørring").selectOption({ label: "Virksomheter stiftet i en periode" });
  await rute.getByLabel("Stiftet fra og med *").fill("01.01.2000");
  await rute.getByLabel("Stiftet til og med *").fill("31.12.2002");
  await rute.getByLabel("Formål eller saksnummer").fill("Playwright sak 10");
  await rute.getByRole("button", { name: "Hent data" }).click();
  await expect(melding).toContainText("Hentet");
  await expect(melding).toBeVisible();

  // Ny markering: meldingen om forrige henting er borte.
  await side.locator('[data-celle="B3"]').click();
  await expect(melding).toBeHidden();

  // Fanebytte: samme.
  await rute.getByLabel("Spørring").selectOption({ label: "Virksomheter stiftet i en periode" });
  await rute.getByRole("button", { name: "Hent data" }).click();
  await expect(melding).toBeVisible();
  await rute.getByRole("tab", { name: "Oppdater" }).click();
  await expect(melding).toBeHidden();

  // Et spørsmål som venter på svar, beholder meldingen selv om brukeren markerer noe annet.
  const [fnr1, fnr2] = personFnr(2);
  if (!fnr1 || !fnr2) throw new Error("fant ikke fødselsnumre i demo-varehuset");
  await side.getByRole("tab", { name: "Ark1" }).click();
  await fyll(side, "A1", [[fnr1], [fnr2]]);
  await marker(side, "A1:A2");
  await rute.getByRole("tab", { name: "Berik kolonne" }).click();
  await rute.getByLabel("Formål eller saksnummer").fill("Playwright sak 11");
  await rute.getByRole("button", { name: "Berik kolonne" }).click();
  const dialog = side.getByRole("alertdialog");
  await expect(dialog).toContainText("Sette inn en overskriftsrad?");
  await expect(melding).toContainText("Beriker");
  await marker(side, "H20");
  await expect(side.getByTestId("markering-info")).toContainText("A1:A2");
  await expect(dialog).toBeVisible();
  await expect(melding).toBeVisible();
  await dialog.getByRole("button", { name: "Sett inn rad" }).click();
  await expect(melding).toContainText("Kolonnen er beriket");
  // Tilleggets egne skrivinger regnes ikke som en ny markering: resultatet blir stående.
  await side.waitForTimeout(500);
  await expect(melding).toContainText("Kolonnen er beriket");
});

test("Berik kolonne leser markeringen selv, har formålsfeltet klart og henter katalogen én gang per type", async ({ page: side }) => {
  await loggInn(side, ...SAKSBEHANDLER);
  const rute = side.getByRole("complementary", { name: "Oppgaverute" });
  const katalogkall: string[] = [];
  side.on("request", (r) => {
    if (r.url().includes("/api/v1/katalog?nokkeltype=")) katalogkall.push(r.url());
  });
  const [fnr1, fnr2, fnr3] = personFnr(3);
  if (!fnr1 || !fnr2 || !fnr3) throw new Error("fant ikke fødselsnumre i demo-varehuset");
  await fyll(side, "A1", [["Fødselsnummer"], [fnr1], [fnr2], [fnr3]]);

  // Ingenting markert som nøkler: ingen knapp å trykke, men formålsfeltet står der.
  await marker(side, "H20");
  await rute.getByRole("tab", { name: "Berik kolonne" }).click();
  await expect(rute.getByRole("button", { name: "Bruk markeringen" })).toHaveCount(0);
  await expect(rute.getByTestId("markering-info")).toContainText("Fant ingen fødselsnumre");
  await expect(rute.getByLabel("Formål eller saksnummer")).toBeVisible();
  await expect(rute.locator("#berik-knapp")).toBeHidden();
  expect(katalogkall).toHaveLength(0);

  // Markeringen leses uten at brukeren gjør noe mer.
  await marker(side, "A1:A4");
  await expect(rute.getByTestId("markering-info")).toContainText("Fant 3 fødselsnumre i A1:A4, første rad er overskrift");
  await expect(rute.locator("#berik-knapp")).toBeVisible();
  await expect(rute.getByLabel("Berikelse").locator("option")).toHaveText(["Person fra fødselsnummer"]);
  expect(katalogkall).toHaveLength(1);

  // Ny markering: leses på nytt, men katalogen for fnr hentes ikke igjen.
  await marker(side, "A2:A3");
  await expect(rute.getByTestId("markering-info")).toContainText("Fant 2 fødselsnumre i A2:A3");
  await marker(side, "A1:A4");
  await expect(rute.getByTestId("markering-info")).toContainText("Fant 3 fødselsnumre i A1:A4");
  expect(katalogkall).toHaveLength(1);

  // Bytter brukeren fane og kommer tilbake, leses markeringen på nytt (fortsatt uten nytt katalogkall).
  await rute.getByRole("tab", { name: "Hent data" }).click();
  await marker(side, "A2:A4");
  await rute.getByRole("tab", { name: "Berik kolonne" }).click();
  await expect(rute.getByTestId("markering-info")).toContainText("Fant 3 fødselsnumre i A2:A4");
  expect(katalogkall).toHaveLength(1);
});

test("overskrift på nøkkelkolonnen skrives bare i tomme celler, og statuskolonnen bare når noe trenger den", async ({ page: side }) => {
  await loggInn(side, ...SAKSBEHANDLER);
  const rute = side.getByRole("complementary", { name: "Oppgaverute" });
  const melding = side.getByTestId("melding");
  const [fnr1, fnr2] = personFnr(2);
  if (!fnr1 || !fnr2) throw new Error("fant ikke fødselsnumre i demo-varehuset");
  await rute.getByLabel("Formål eller saksnummer").fill("Playwright sak 12");

  // 1. Ingen ledig rad: spørsmålet har et felt med «Fødselsnummer», og brukeren kan skrive noe annet.
  await fyll(side, "A1", [[fnr1], [fnr2]]);
  await marker(side, "A1:A2");
  await rute.getByRole("tab", { name: "Berik kolonne" }).click();
  await expect(rute.getByTestId("markering-info")).toContainText("Fant 2 fødselsnumre i A1:A2");
  await rute.getByRole("button", { name: "Berik kolonne" }).click();
  const dialog = side.getByRole("alertdialog");
  const felt = dialog.getByLabel("Overskrift på kolonnen med nøklene");
  await expect(felt).toHaveValue("Fødselsnummer");
  await felt.fill("Personnummer");
  await dialog.getByRole("button", { name: "Sett inn rad" }).click();
  await expect(melding).toContainText("2 med treff");
  await expect(celle(side, "A1")).toHaveText("Personnummer");
  await expect(celle(side, "B1")).toHaveText("fornavn");
  // Alle nøklene hadde ett treff: ingen statuskolonne (personspørringen gir seks kolonner, B–G).
  await expect(celle(side, "G1")).toHaveText("poststed");
  await expect(celle(side, "H1")).toBeEmpty();
  await expect(side.getByText("Datasheet-status")).toHaveCount(0);

  // 2. Ledig rad over markeringen: ingen spørsmål, og «Fødselsnummer» skrives over nøklene.
  await fyll(side, "J3", [[fnr1]]);
  await marker(side, "J3");
  await expect(rute.getByTestId("markering-info")).toContainText("Fant 1 fødselsnummer i J3:J3");
  await rute.getByRole("button", { name: "Berik kolonne" }).click();
  await expect(melding).toContainText("1 med treff");
  await expect(dialog).toBeHidden();
  await expect(celle(side, "J2")).toHaveText("Fødselsnummer");
  await expect(celle(side, "K2")).toHaveText("fornavn");

  // 3. Står det noe i cellen over nøklene, røres den ikke.
  await fyll(side, "S2", [["Mitt notat"]]);
  await fyll(side, "S3", [[fnr2]]);
  await marker(side, "S3");
  await expect(rute.getByTestId("markering-info")).toContainText("Fant 1 fødselsnummer i S3:S3");
  await rute.getByRole("button", { name: "Berik kolonne" }).click();
  await expect(melding).toContainText("1 med treff");
  await expect(celle(side, "S2")).toHaveText("Mitt notat");
  await expect(celle(side, "T2")).toHaveText("fornavn");
});

test("demoen kan prøves uten terminalen: personer på et poststed og orgnr-berikelse uten «N treff»", async ({ page: side }) => {
  await loggInn(side, ...SAKSBEHANDLER);
  const rute = side.getByRole("complementary", { name: "Oppgaverute" });
  const melding = side.getByTestId("melding");

  // Personer med fødselsnummer, med den valgfrie født etter-datoen.
  await rute.getByLabel("Spørring").selectOption({ label: "Personer på et poststed" });
  await rute.getByLabel("Poststed, f.eks. Sørli *").fill("Sørli");
  await rute.getByLabel("Formål eller saksnummer").fill("Playwright sak 14");
  await rute.getByRole("button", { name: "Hent data" }).click();
  await expect(melding).toContainText("Hentet 64 rader til arket «Personer på et poststed»");
  await expect(celle(side, "A1")).toHaveText("fnr");
  await rute.getByLabel("Bare personer født etter denne datoen").fill("01.01.1980");
  await rute.getByRole("button", { name: "Hent data" }).click();
  await expect(melding).toContainText("Hentet 36 rader til arket «Personer på et poststed (2)»");

  // Virksomheter stiftet i 2020, og orgnr-kolonnen beriket med navn, orgform, bransje og poststed.
  await rute.getByLabel("Spørring").selectOption({ label: "Virksomheter stiftet i en periode" });
  await rute.getByLabel("Stiftet fra og med *").fill("01.01.2020");
  await rute.getByLabel("Stiftet til og med *").fill("31.12.2020");
  await rute.getByRole("button", { name: "Hent data" }).click();
  await expect(melding).toContainText("Hentet 5 rader til arket «Virksomheter stiftet i en»");
  const orgnr = await side.evaluate(() => {
    const x = (window as unknown as { datasheetExcel: { finnArk: (n: string) => { verdi: (r: number, k: number) => string } } }).datasheetExcel;
    const ark = x.finnArk("Virksomheter stiftet i en");
    return [1, 2, 3, 4, 5].map((r) => ark.verdi(r, 0));
  });
  await side.getByRole("tab", { name: "Ark1" }).click();
  await fyll(side, "A1", [["orgnr"], ...orgnr.map((o) => [o])]);
  await marker(side, "A1:A6");
  await rute.getByRole("tab", { name: "Berik kolonne" }).click();
  await expect(rute.getByTestId("markering-info")).toContainText("Fant 5 organisasjonsnumre i A1:A6, første rad er overskrift");
  await expect(rute.getByLabel("Berikelse").locator("option")).toHaveCount(2);
  await rute.getByLabel("Berikelse").selectOption({ label: "Virksomhet fra organisasjonsnummer" });
  await rute.getByRole("button", { name: "Berik kolonne" }).click();
  await expect(melding).toContainText("5 med treff");
  await expect(melding).not.toContainText("flere treff");
  await expect(melding).not.toContainText("uten treff");
  await expect(celle(side, "B1")).toHaveText("navn");
  await expect(celle(side, "E1")).toHaveText("poststed");
  await expect(celle(side, "B2")).not.toBeEmpty();
  await expect(celle(side, "E6")).not.toBeEmpty();
  // Én rad per nøkkel, så ingen statuskolonne.
  await expect(celle(side, "F1")).toBeEmpty();
});

test("«Oppdater» gjentar ikke opplysningene som står i boksen «Hentet med Datasheet»", async ({ page: side }) => {
  await loggInn(side, ...SAKSBEHANDLER);
  const rute = side.getByRole("complementary", { name: "Oppgaverute" });
  await rute.getByLabel("Spørring").selectOption({ label: "Virksomheter stiftet i en periode" });
  await rute.getByLabel("Stiftet fra og med *").fill("01.01.2000");
  await rute.getByLabel("Stiftet til og med *").fill("31.12.2002");
  await rute.getByLabel("Formål eller saksnummer").fill("Playwright sak 13");
  await rute.getByRole("button", { name: "Hent data" }).click();
  await expect(side.getByTestId("melding")).toContainText("Hentet");
  await side.locator('[data-celle="B2"]').click();
  await rute.getByRole("tab", { name: "Oppdater" }).click();
  await expect(rute.getByTestId("hentet-info")).toContainText("Hentet med Datasheet");
  await expect(rute.getByTestId("hentet-info")).toContainText("Playwright sak 13");
  await expect(rute.getByTestId("tabell-info")).toHaveText("");

  // Uten tabell i markeringen finnes ingen boks, og da sier linjen hva som mangler.
  await marker(side, "H20");
  await rute.getByRole("tab", { name: "Hent data" }).click();
  await rute.getByRole("tab", { name: "Oppdater" }).click();
  await expect(rute.getByTestId("hentet-info")).toBeHidden();
  await expect(rute.getByTestId("tabell-info")).toContainText("Ingen tabell er markert");
});
