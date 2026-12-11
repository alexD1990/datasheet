// Hvordan innloggingssiden åpnes. Innloggingen starter alltid på palogging.html på tilleggets egen
// adresse (Office krever det for dialoger), som sender videre til identitetsleverandøren og tilbake.
// Når den er ferdig, sender den adressen den kom tilbake til (med code og state) til tillegget.

export class AvbruttInnlogging extends Error {
  constructor() {
    super("Innloggingen ble avbrutt.");
  }
}

/** Åpner innloggingen på `url` og gir adressen identitetsleverandøren sendte tilbake til. */
export type InnloggingsVindu = (url: string) => Promise<string>;

/** I en vanlig nettleser: et sprettoppvindu som svarer med postMessage. */
export const sprettopp: InnloggingsVindu = (url) =>
  new Promise((ok, feil) => {
    const vindu = window.open(url, "datasheet-innlogging", "popup,width=480,height=640");
    if (!vindu) {
      feil(new Error("Nettleseren stoppet innloggingsvinduet. Tillat sprettoppvinduer for denne siden."));
      return;
    }
    const lytter = (e: MessageEvent): void => {
      if (e.origin !== window.location.origin || e.source !== vindu) return;
      const data = e.data as { datasheetInnlogging?: unknown };
      if (typeof data.datasheetInnlogging !== "string") return;
      window.removeEventListener("message", lytter);
      clearInterval(sjekk);
      ok(data.datasheetInnlogging);
    };
    window.addEventListener("message", lytter);
    const sjekk = setInterval(() => {
      if (vindu.closed) {
        clearInterval(sjekk);
        window.removeEventListener("message", lytter);
        feil(new AvbruttInnlogging());
      }
    }, 500);
  });

/** I Excel: en Office-dialog som svarer med messageParent. */
export const officeDialog: InnloggingsVindu = (url) =>
  new Promise((ok, feil) => {
    const start = new URL(url);
    start.searchParams.set("modus", "office");
    Office.context.ui.displayDialogAsync(start.toString(), { height: 60, width: 30, promptBeforeOpen: false }, (res) => {
      if (res.status !== Office.AsyncResultStatus.Succeeded) {
        feil(new Error(`Kunne ikke åpne innloggingen: ${res.error.message}`));
        return;
      }
      const dialog = res.value;
      dialog.addEventHandler(Office.EventType.DialogMessageReceived, (arg) => {
        dialog.close();
        if ("message" in arg) ok(arg.message);
        else feil(new AvbruttInnlogging());
      });
      dialog.addEventHandler(Office.EventType.DialogEventReceived, () => {
        feil(new AvbruttInnlogging());
      });
    });
  });
