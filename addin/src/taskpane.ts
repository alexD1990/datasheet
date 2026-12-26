// Inngangen i Excel (taskpane.html). Delt kjøretid: høyreklikkmenyen kaller `berikKolonne` i
// samme kjøretid som oppgaveruten.
import "./stil.css";
import { OfficeExcel } from "./excel/office";
import { registrerHandlinger } from "./meny";
import { hentOppsett } from "./oppsett";
import { erInnloggingsretur, fullforInnloggingsretur } from "./palogging/retur";
import { lagPalogging } from "./palogging/velg";
import { officeDialog } from "./palogging/vindu";
import { Oppgaverute } from "./rute";

const rot = document.getElementById("app");

async function start(): Promise<Oppgaverute | null> {
  if (!rot) return null;
  try {
    const oppsett = await hentOppsett();
    const tilbake = new URL("palogging.html", window.location.href).toString();
    const rute = new Oppgaverute(rot, {
      excel: new OfficeExcel(),
      palogging: lagPalogging(oppsett, officeDialog, tilbake),
      oppsett,
      lager: window.sessionStorage,
    });
    await rute.start();
    return rute;
  } catch (e) {
    rot.textContent = `Tillegget kunne ikke starte: ${e instanceof Error ? e.message : String(e)}`;
    return null;
  }
}

if (erInnloggingsretur(window.location)) {
  void fullforInnloggingsretur(
    () => import("@azure/msal-browser/redirect-bridge"),
    (tekst) => {
      const app = document.getElementById("app");
      if (app) app.textContent = tekst;
    },
  );
} else {
  void Office.onReady(() => {
    const rute = start();
    registrerHandlinger(Office.actions, () => rute, () => Office.addin.showAsTaskpane());
  });
}
