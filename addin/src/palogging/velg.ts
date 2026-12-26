// Velger pålogging fra oppsettet.
import type { Oppsett } from "../oppsett";
import { DemoPalogging } from "./demo";
import { EntraPalogging } from "./entra";
import type { Palogging } from "./flate";
import { KeycloakPalogging } from "./keycloak";
import type { InnloggingsVindu } from "./vindu";

export function lagPalogging(oppsett: Oppsett, vindu: InnloggingsVindu, tilbake: string): Palogging {
  if (oppsett.palogging === "demo") return new DemoPalogging(oppsett.api);
  if (oppsett.palogging === "entra" && oppsett.entra) return new EntraPalogging(oppsett.entra);
  if (oppsett.palogging === "keycloak" && oppsett.keycloak) return new KeycloakPalogging(oppsett.keycloak, tilbake, vindu);
  throw new Error(`ugyldig pålogging i oppsettet: ${oppsett.palogging}`);
}
