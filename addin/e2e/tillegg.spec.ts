// Ende-til-ende i nettleservarianten mot compose: Keycloak, ekte API og demo-varehuset.
import { expect, test } from "@playwright/test";
import { celle, fyll, loggInn, marker, orgnrMedKontoer, personFnr } from "./hjelp";

// Excel tillater høyst 31 tegn i et arknavn; navnet kuttes ved et ordskille.
const ARK = "Virksomheter stiftet i en";

test("saksbehandler henter data, beriker fødselsnumre og oppdaterer tabellen", async ({ page: side }) => {
  await loggInn(side, "saksbehandler", "TEST_SAKSBEHANDLER_PASSORD");
  const rute = side.getByRole("complementary", { name: "Oppgaverute" });
  const melding = side.getByTestId("melding");

  // --- Hent data med parameterskjema ---
  await rute.getByLabel("Spørring").selectOption({ label: "Virksomheter stiftet i en periode" });
  await rute.getByLabel("Stiftet fra og med *").fill("01.01.2000");
  await rute.getByLabel("Stiftet til og med *").fill("31.12.2025");
  await rute.getByLabel("F.eks. AS, ENK, ANS eller SA").fill("AS");
  // Formålet står rett over kjøreknappen og er synlig uten å rulle.
  await expect(rute.locator("#handling-hent").getByLabel("Formål eller saksnummer")).toBeInViewport();
  await rute.getByLabel("Formål eller saksnummer").fill("Playwright sak 1");
  await rute.getByRole("button", { name: "Hent data" }).click();
  await expect(melding).toContainText(`rader til arket «${ARK}»`);
  await expect(melding.getByTestId("kjoring-id")).toContainText(/Kjørings-ID: [0-9a-f-]{36}/);
  await expect(side.getByRole("tab", { name: ARK })).toHaveAttribute("aria-selected", "true");
  await expect(celle(side, "A1")).toHaveText("orgnr");
  await expect(celle(side, "C2")).toHaveText("AS");
  const forsteKjoring = await melding.getByTestId("kjoring-id").textContent();
  // Typer: orgnr er tekst (venstrejustert), og stiftet er en ekte dato som vises som dd.mm.åååå.
  await expect(celle(side, "E2")).toHaveText(/^\d{2}\.\d{2}\.\d{4}$/);
  const typer = await side.evaluate(() => {
    const x = (window as unknown as { datasheetExcel: { finnArk: (n: string) => { hent: (r: number, k: number) => { format: string; verdi: unknown } | undefined } } }).datasheetExcel;
    const ark = x.finnArk("Virksomheter stiftet i en");
    return { orgnr: ark.hent(1, 0)?.format, stiftet: ark.hent(1, 4)?.format, stiftetVerdi: typeof ark.hent(1, 4)?.verdi };
  });
  expect(typer).toEqual({ orgnr: "tekst", stiftet: "dato", stiftetVerdi: "number" });
  // Parameterne som ble brukt, vises når en celle i tabellen er valgt.
  await side.locator('[data-celle="B2"]').click();
  const info = rute.getByTestId("hentet-info");
  await expect(info).toContainText("Stiftet fra og med: 01.01.2000");
  await expect(info).toContainText("Stiftet til og med: 31.12.2025");
  await expect(info).toContainText("Formål");
  await expect(info).toContainText("Playwright sak 1");
  await expect(info).toContainText("Svaret var ikke avkortet");
  await expect(info).toContainText(/\d+ rader/);
  // Merknad på tabellens første overskrift.
  await expect(celle(side, "A1")).toHaveAttribute("title", /Parametere: .*01\.01\.2000/);

  // --- Berik en kolonne med fødselsnumre: en ugyldig nøkkel og en tom celle ---
  await side.getByRole("tab", { name: "Ark1" }).click();
  const [fnr1, fnr2] = personFnr(2);
  if (!fnr1 || !fnr2) throw new Error("fant ikke fødselsnumre i demo-varehuset");
  await fyll(side, "A1", [["Fødselsnummer"], [fnr1], [""], [`${fnr2.slice(0, 6)} ${fnr2.slice(6)}`], ["12345678901"]]);
  await marker(side, "A1:A5");
  await rute.getByRole("tab", { name: "Berik kolonne" }).click();
  await expect(rute.getByTestId("markering-info")).toContainText("Fant 2 fødselsnumre i A1:A5, første rad er overskrift, 1 tom celle hoppes over, 1 ser ugyldig ut");
  await expect(rute.getByLabel("Berikelse")).toHaveValue(/\d+/);
  await expect(rute.getByLabel("Berikelse").locator("option")).toHaveText(["Person fra fødselsnummer"]);
  await rute.getByRole("button", { name: "Berik kolonne" }).click();
  await expect(melding).toContainText("2 med treff");
  await expect(melding).toContainText("1 ugyldig (");
  await expect(celle(side, "B1")).toHaveText("fornavn");
  // Hver overskrift har en merknad med spørringen og kjørings-ID-en.
  await expect(celle(side, "B1")).toHaveAttribute("title", /Fra «Person fra fødselsnummer»\nKjørings-ID: [0-9a-f-]{36}/);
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
  await rute.getByRole("button", { name: "Berik kolonne" }).click();
  await expect(side.getByRole("alertdialog")).toContainText("Det står allerede data");
  await side.getByRole("button", { name: "Avbryt" }).click();
  await expect(melding).toContainText("Ingenting er endret");
  await expect(celle(side, "B1")).toHaveText("fornavn");

  // --- Oppdater den hentede tabellen ---
  await side.getByRole("tab", { name: ARK }).click();
  await side.locator('[data-celle="B3"]').click();
  await rute.getByRole("tab", { name: "Oppdater" }).click();
  // Boksen «Hentet med Datasheet» sier spørring, tid og formål; linjen under gjentar ikke det.
  await expect(rute.getByTestId("hentet-info")).toContainText("Hentet med Datasheet: «Virksomheter stiftet i en periode»");
  await expect(rute.getByTestId("tabell-info")).toHaveText("");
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
  // Orgnr har to berikelser i demoen: kontoer (flere rader per nøkkel) og virksomhet (én rad).
  await expect(rute.getByLabel("Berikelse").locator("option")).toHaveCount(2);
  await rute.getByLabel("Berikelse").selectOption({ label: "Kontoer for organisasjonsnummer" });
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

test("«Oppdater» uten plass legger svaret på et nytt ark og lar det gamle stå", async ({ page: side }) => {
  await loggInn(side, "saksbehandler", "TEST_SAKSBEHANDLER_PASSORD");
  const rute = side.getByRole("complementary", { name: "Oppgaverute" });
  await rute.getByLabel("Spørring").selectOption({ label: "Virksomheter stiftet i en periode" });
  await rute.getByLabel("Stiftet fra og med *").fill("01.01.2020");
  await rute.getByLabel("Stiftet til og med *").fill("31.03.2020");
  await rute.getByLabel("Formål eller saksnummer").fill("Playwright sak 3");
  await rute.getByRole("button", { name: "Hent data" }).click();
  await expect(side.getByTestId("melding")).toContainText("rader til arket");
  // Gjør svaret større ved å utvide perioden i metadataene, og legg noe rett under tabellen.
  const rader = await side.evaluate(async () => {
    type T = { id: string; omrade: { rader: number } };
    const x = (window as unknown as { datasheetExcel: { tabeller: Map<string, T>; lesMetadata: (id: string) => Promise<{ parametre: Record<string, unknown> } | null>; lagreMetadata: (id: string, m: unknown) => Promise<void> } }).datasheetExcel;
    const t = [...x.tabeller.values()][0];
    if (!t) throw new Error("ingen tabell");
    const m = await x.lesMetadata(t.id);
    if (!m) throw new Error("ingen metadata");
    await x.lagreMetadata(t.id, { ...m, parametre: { ...m.parametre, fra: "2000-01-01", til: "2025-12-31" } });
    return t.omrade.rader;
  });
  await fyll(side, `A${String(rader + 2)}`, [["Mitt notat"]]);
  await side.locator('[data-celle="A1"]').click();
  await rute.getByRole("tab", { name: "Oppdater" }).click();
  await rute.getByRole("button", { name: "Oppdater tabellen" }).click();
  await side.getByRole("button", { name: "Bruk samme formål" }).click();
  await expect(side.getByRole("alertdialog")).toContainText("legge det nye svaret på et nytt ark");
  await side.getByRole("button", { name: "Legg på nytt ark" }).click();
  await expect(side.getByTestId("melding")).toContainText("Den gamle tabellen er ikke endret");
  // Arknavnet kortes inn så « (2)» får plass innenfor 31 tegn.
  await expect(side.getByRole("tab", { name: /^Virksomheter .* \(2\)$/ })).toHaveAttribute("aria-selected", "true");
  const etter = await side.evaluate(async () => {
    type T = { id: string; omrade: { ark: string; rader: number } };
    const x = (window as unknown as { datasheetExcel: { tabeller: Map<string, T>; lesMetadata: (id: string) => Promise<unknown>; finnArk: (n: string) => { verdi: (r: number, k: number) => unknown } } }).datasheetExcel;
    const t = [...x.tabeller.values()];
    return Promise.all(t.map(async (v) => ({ ark: v.omrade.ark, rader: v.omrade.rader, meta: (await x.lesMetadata(v.id)) !== null })));
  });
  expect(etter).toHaveLength(2);
  expect(etter[0]).toEqual({ ark: ARK, rader, meta: false });
  expect(etter[1]?.meta).toBe(true);
  expect(etter[1]?.rader).toBeGreaterThan(rader);
  await side.getByRole("tab", { name: ARK, exact: true }).click();
  await expect(celle(side, `A${String(rader + 2)}`)).toHaveText("Mitt notat");
});

test("manglende formål blir stoppet", async ({ page: side }) => {
  await loggInn(side, "saksbehandler", "TEST_SAKSBEHANDLER_PASSORD");
  const rute = side.getByRole("complementary", { name: "Oppgaverute" });
  await rute.getByLabel("Formål eller saksnummer").fill("");
  const [fnr] = personFnr(1);
  await fyll(side, "A1", [[fnr ?? ""]]);
  await marker(side, "A1");
  await rute.getByRole("tab", { name: "Berik kolonne" }).click();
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
