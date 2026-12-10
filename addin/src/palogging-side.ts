// palogging.html: åpnes i et sprettoppvindu (nettleser) eller en Office-dialog (Excel).
// 1. Med state og code_challenge fra tillegget: send videre til identitetsleverandøren. Adressen
//    bygges her fra oppsettet, så siden ikke kan brukes til å sende noen videre til en annen adresse.
// 2. Tilbake med code eller error: send adressen til tillegget og lukk.
import { hentOppsett } from "./oppsett";
import { hentEndepunkter } from "./palogging/keycloak";
import { GYLDIG_PKCE_VERDI } from "./palogging/pkce";

const MODUS = "datasheet.innlogging.modus";
const melding = document.getElementById("melding");
const vis = (t: string): void => {
  if (melding) melding.textContent = t;
};

function lastOfficeJs(): Promise<void> {
  return new Promise((ok, feil) => {
    const s = document.createElement("script");
    s.src = "https://appsforoffice.microsoft.com/lib/1/hosted/office.js";
    s.onload = () => {
      void Office.onReady(() => {
        ok();
      });
    };
    s.onerror = () => {
      feil(new Error("office.js kunne ikke lastes"));
    };
    document.head.append(s);
  });
}

async function tilbake(): Promise<void> {
  const svar = window.location.href;
  if (sessionStorage.getItem(MODUS) === "office") {
    await lastOfficeJs();
    Office.context.ui.messageParent(svar);
    return;
  }
  const opener = window.opener as Window | null;
  if (!opener) {
    vis("Innloggingen er ferdig, men vinduet som startet den, finnes ikke lenger. Lukk dette vinduet.");
    return;
  }
  opener.postMessage({ datasheetInnlogging: svar }, window.location.origin);
  window.close();
}

async function videre(state: string, challenge: string): Promise<void> {
  if (!GYLDIG_PKCE_VERDI.test(state) || !GYLDIG_PKCE_VERDI.test(challenge)) throw new Error("ugyldig forespørsel");
  sessionStorage.setItem(MODUS, new URLSearchParams(window.location.search).get("modus") === "office" ? "office" : "nettleser");
  const oppsett = await hentOppsett();
  if (!oppsett.keycloak) throw new Error("Innlogging her brukes bare med Keycloak.");
  const e = await hentEndepunkter(oppsett.keycloak.utsteder);
  const url = new URL(e.autorisasjon);
  url.search = new URLSearchParams({
    client_id: oppsett.keycloak.klientId,
    redirect_uri: `${window.location.origin}${window.location.pathname}`,
    response_type: "code",
    scope: oppsett.keycloak.scope,
    state,
    code_challenge: challenge,
    code_challenge_method: "S256",
  }).toString();
  window.location.replace(url.toString());
}

const p = new URLSearchParams(window.location.search);
const state = p.get("state");
const challenge = p.get("code_challenge");
(p.has("code") || p.has("error")
  ? tilbake()
  : state && challenge
    ? videre(state, challenge)
    : Promise.reject(new Error("siden ble åpnet uten innlogging"))
).catch((e: unknown) => {
  vis(`Innloggingen feilet: ${e instanceof Error ? e.message : String(e)}`);
});
