// Porten for fase 3: hele flyten fra utkast til logg, mot compose.
import { readFileSync } from "node:fs";
import { expect, test } from "@playwright/test";
import { api, loggInn, skrivSql, varehus } from "./hjelp";

test("analytiker lager, dataansvarlig godkjenner, saksbehandler kjører, styring ser loggen", async ({ browser }) => {
  const navn = `Fornavn fra fnr ${String(Date.now())}`;
  const [fnr1, fnr2] = varehus("SELECT fnr FROM datasheet.person ORDER BY fnr LIMIT 2");
  // Det 11. fødselsnummeret står på demolisten «Ansatte (demo)» (demo/sporringer).
  const [ansatt] = varehus("SELECT fnr FROM datasheet.person ORDER BY fnr OFFSET 10 LIMIT 1");
  if (!fnr1 || !fnr2 || !ansatt) throw new Error("fant ikke fødselsnumre i demo-varehuset");

  // 1. Analytikeren lager en berikelse, testkjører den og sender den.
  const an = await loggInn(browser, "analytiker");
  await expect(an.locator("nav")).not.toContainText("Logg");
  await an.getByRole("link", { name: "Ny spørring" }).click();
  await an.locator('input[name="navn"]').fill(navn);
  await an.locator('textarea[name="beskrivelse"]').fill("Fornavn og etternavn for fødselsnumre (porttest).");
  await an.locator('input[name="dataklasse"]').fill("personopplysninger");
  await an.locator('select[name="inn_nokkeltype"]').selectOption("fnr");
  await skrivSql(an, "SELECT p.fnr AS nokkel, p.fornavn, p.etternavn\nFROM datasheet.person p\nWHERE p.fnr = ANY(:nokler)");
  await an.getByRole("button", { name: "Lag utkast" }).click();
  await expect(an.getByTestId("sporringsnavn")).toHaveText(navn);
  const id = Number(/#\/sporring\/(\d+)/.exec(an.url())?.[1]);
  expect(id).toBeGreaterThan(0);

  const test_ = an.getByTestId("testpanel");
  await test_.locator('textarea[name="nokler"]').fill(`${fnr1}\n${fnr2}`);
  await test_.getByRole("button", { name: "Testkjør" }).click();
  await expect(test_.getByTestId("testresultat").locator("tbody tr")).toHaveCount(2);
  await expect(test_.getByTestId("testinfo")).toContainText("Logget som test");

  const send = an.getByTestId("send");
  await send.getByRole("button", { name: "Legg til gruppe" }).click();
  await send.getByLabel("Gruppe-ID").fill("saksbehandlere");
  await send.getByLabel("Visningsnavn").fill("Saksbehandlere");
  await send.getByLabel("Kommentar til dataansvarlig").fill("Til porttesten.");
  await send.getByRole("button", { name: "Send til godkjenning" }).click();
  await expect(an.getByTestId("melding-ok")).toContainText("Sendt til godkjenning");
  await expect(an.getByTestId("godkjenning")).toBeVisible();

  // Analytikeren kan ikke godkjenne (rollen mangler), og databasen håndhever fireøyneprinsippet
  // (tests/test_admin.py). Saksbehandleren når verken admin eller styring.
  const versjonId = ((await api("analytiker", "GET", `/admin/sporringer/${String(id)}`)).data as { versjoner: { id: number; status: string }[] })
    .versjoner.find((v) => v.status === "til_godkjenning")?.id;
  const egen = await api("analytiker", "POST", `/admin/versjoner/${String(versjonId)}/godkjenn`, {});
  expect(egen.status).toBe(403);
  expect(JSON.stringify(egen.data)).toContain("dataansvarlig");
  for (const sti of ["/admin/sporringer", "/styring/logg", "/styring/avvik", "/styring/logg/verifiser"]) {
    expect((await api("saksbehandler", "GET", sti)).status, sti).toBe(403);
  }
  await an.context().close();

  // 2. Dataansvarlig godkjenner med SQL, test og foreslåtte grupper side om side, og gir tilgang.
  const da = await loggInn(browser, "dataansvarlig");
  await da.getByRole("link", { name: "Til godkjenning" }).click();
  await da.getByRole("link", { name: navn }).click();
  const godkjenning = da.getByTestId("godkjenning");
  await expect(godkjenning.getByTestId("foreslatte")).toContainText("Saksbehandlere (saksbehandlere)");
  await expect(godkjenning.getByTestId("sql-editor")).toContainText("ANY(:nokler)");
  await godkjenning.locator('textarea[name="nokler"]').fill(fnr1);
  await godkjenning.getByRole("button", { name: "Testkjør" }).click();
  await expect(godkjenning.getByTestId("testresultat").locator("tbody tr")).toHaveCount(1);
  await godkjenning.getByRole("button", { name: "Godkjenn" }).click();
  await expect(da.getByTestId("melding-ok")).toContainText("godkjent og publisert");
  await expect(da.getByTestId("publisert")).toBeVisible();
  await expect(da.getByTestId("tilganger")).toContainText("Saksbehandlere (saksbehandlere)");

  // 3. Saksbehandleren kjører den via API-et, også på en ansatt (overvåket nøkkel).
  const formaal = `Porttest sak ${String(id)}`;
  const kjoring = await api("saksbehandler", "POST", `/berik/${String(id)}`, { nokler: [fnr1, ansatt], formaal });
  expect(kjoring.status).toBe(200);
  expect((kjoring.data as { rader: unknown[] }).rader).toHaveLength(2);

  // 4. Dataansvarlig finner kjøringen i loggen, eksporterer, verifiserer og ser avviket.
  await da.getByRole("link", { name: "Logg", exact: true }).click();
  await da.getByLabel("Bruker", { exact: true }).fill("saksbehandler");
  await da.getByLabel("Spørrings-ID").fill(String(id));
  await da.getByRole("button", { name: "Søk" }).click();
  await expect(da.getByTestId("treff")).toContainText("1 kjøring.");
  await expect(da.getByTestId("logg")).toContainText(formaal);

  const nedlasting = da.waitForEvent("download");
  await da.getByRole("button", { name: "Eksporter CSV" }).click();
  const fil = await (await nedlasting).path();
  const csv = readFileSync(fil, "utf8");
  expect(csv.startsWith("﻿id;kjoring_id;tid")).toBe(true);
  expect(csv).toContain(formaal);

  await da.getByRole("link", { name: "Verifisering" }).click();
  await da.getByRole("button", { name: "Verifiser kjedene" }).click();
  await expect(da.getByTestId("kjede-kjoring")).toContainText("Kjeden er hel");
  await expect(da.getByTestId("kjede-styring")).toContainText("Kjeden er hel");

  await da.getByRole("link", { name: "Avvik" }).click();
  const avvik = da.getByTestId("avvik").locator("tr", { hasText: navn }).filter({ hasText: "Overvåket nøkkel" });
  await expect(avvik).toHaveCount(1);
  await avvik.getByLabel("Kommentar").fill("Kontrollert: sak om ansatt (porttest).");
  await avvik.getByRole("button", { name: "Behandlet" }).click();
  await expect(da.getByTestId("melding-ok")).toContainText("behandlet");

  // Styringssøkene er selv logget.
  await da.getByRole("link", { name: "Styringslogg" }).click();
  const logg = da.getByTestId("styringslogg");
  for (const handling of ["logg_sok", "logg_eksport", "logg_verifisering", "avvik_sok", "avvik_behandlet"]) {
    await expect(logg.locator(`tr[data-handling="${handling}"]`, { hasText: "dataansvarlig" }).first()).toBeVisible();
  }

  // Rydd: dataansvarlig trekker spørringen, så saksbehandlerens katalog er som før (tilleggstestene).
  await da.goto(`./#/sporring/${String(id)}`);
  const publisert = da.getByTestId("publisert");
  await publisert.getByText("Trekk spørringen").click();
  await publisert.getByLabel("Begrunnelse for å trekke").fill("Porttesten er ferdig.");
  await publisert.getByRole("button", { name: "Trekk", exact: true }).click();
  await expect(da.getByTestId("melding-ok")).toContainText("trukket");
  await da.context().close();
});

test("saksbehandler får ingen sider i admin-web", async ({ browser }) => {
  const sb = await loggInn(browser, "saksbehandler");
  await expect(sb.getByTestId("ingen-rolle")).toContainText("Du har ingen rolle");
  await expect(sb.locator("nav a")).toHaveCount(0);
  await sb.context().close();
});

// Rettelser etter test i ekte admin-web (2026-12-11): lesbare tekster i listene.
test("loggen og avvikene bruker lesbare tekster, og kjørings-ID-en er en lenke til loggen", async ({ browser }) => {
  // En kjøring uten den valgfrie parameteren `orgform`: den logges som null og skal vises som «–».
  const katalog = (await api("saksbehandler", "GET", "/katalog")).data as { id: number; navn: string }[];
  const virksomheter = katalog.find((o) => o.navn === "Virksomheter stiftet i en periode");
  if (!virksomheter) throw new Error("fant ikke demospørringen om virksomheter");
  const formaal = `Porttest lesbar logg ${String(Date.now())}`;
  const k = await api("saksbehandler", "POST", `/kjor/${String(virksomheter.id)}`, { parametre: { fra: "2000-01-01", til: "2005-12-31" }, formaal });
  expect(k.status).toBe(200);

  const da = await loggInn(browser, "dataansvarlig");
  await da.getByRole("link", { name: "Logg", exact: true }).click();
  await da.getByLabel("Spørrings-ID").fill(String(virksomheter.id));
  await da.getByRole("button", { name: "Søk" }).click();
  const rad = da.getByTestId("logg").locator("tr", { hasText: formaal });
  await expect(rad).toHaveCount(1);
  await expect(rad.locator(".parametre")).toContainText("orgform=–");
  await expect(rad.locator(".parametre")).not.toContainText("null");
  // Brukeren vises med navn; ID-en står som verktøytips.
  const bruker = rad.locator(".bruker");
  await expect(bruker).toHaveText("saksbehandler");
  await expect(bruker).toHaveAttribute("title", /^Bruker-ID: [0-9a-f-]{36}$/);
  await expect(rad.locator("td").nth(1)).not.toContainText("(");

  // Avvik: riktig entall, god norsk, og kjørings-ID-en er en lenke til kjøringen i loggen.
  await da.getByRole("link", { name: "Avvik" }).click();
  const tabell = da.getByTestId("avvik");
  await expect(tabell).toBeVisible();
  await expect(tabell).not.toContainText("1 nøkler");
  await expect(tabell).not.toContainText("eller flere på");
  await expect(tabell).toContainText("Oppslag på 1 nøkkel fra listen");
  await expect(tabell).toContainText("Minst 2 avviste forsøk i løpet av en time.");
  await expect(tabell).not.toContainText(/\w+ \(8b580b3e/);
  const lenke = tabell.getByTestId("kjoring-lenke").first();
  const kjoringId = (await lenke.textContent()) ?? "";
  await lenke.click();
  await expect(da).toHaveURL(new RegExp(`#/logg/${kjoringId}$`));
  await expect(da.getByTestId("treff")).toContainText("1 kjøring.");
  await expect(da.getByTestId("logg")).toContainText(kjoringId);
  await expect(da.getByTestId("kjoring-filter")).toContainText(kjoringId);
  await da.getByRole("button", { name: "Vis alle" }).click();
  await expect(da.getByTestId("kjoring-filter")).toBeHidden();
  await expect(da.getByTestId("treff")).not.toContainText("1 kjøring.");

  // Demokjøringer kan kjennes igjen: alle har formål som starter med «Demo:», også de avviste.
  await da.getByLabel("Status").selectOption("avvist");
  await da.getByLabel("Bruker", { exact: true }).fill("saksbehandler");
  await da.getByRole("button", { name: "Søk" }).click();
  await expect(da.getByTestId("logg").locator("tr", { hasText: "Demo: forsøk med for mange nøkler" }).first()).toBeVisible();

  // Verifisering: sier at antall og siste hash bør noteres utenfor databasen, og hvorfor.
  await da.getByRole("link", { name: "Verifisering" }).click();
  await da.getByRole("button", { name: "Verifiser kjedene" }).click();
  const kjede = da.getByTestId("kjede-kjoring");
  await expect(kjede).toContainText("Noter antall rader og siste hash et sted utenfor databasen");
  await expect(kjede).toContainText("Fjernes de siste radene, er kjeden fortsatt hel");
  await expect(kjede).not.toContainText("kontrollpunktet utenfor metadatabasen.");

  // Versjonsnummer: demospørringen med én versjon står som v1, ikke som radens ID.
  await da.getByRole("link", { name: "Til godkjenning" }).click();
  await expect(da.getByTestId("sporringer").locator("tr", { hasText: "Personer etter postnummer" })).toContainText("v1 til godkjenning");
  await da.context().close();
});
