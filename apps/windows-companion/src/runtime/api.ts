import os from "node:os";
import type { PairingClaimResult, StoredIdentity } from "./types";
import { APP_VERSION } from "./config";

export async function claimPairing(
  identity: StoredIdentity,
  pairingToken: string,
): Promise<PairingClaimResult> {
  const endpoint = `${identity.apiBaseUrl.replace(/\/+$/, "")}/device-pairing/claim`;
  const response = await fetch(endpoint, {
    method: "POST",
    headers: {
      "content-type": "application/json",
      accept: "application/json",
    },
    body: JSON.stringify({
      pairing_token: pairingToken.trim(),
      device_key: identity.deviceKey,
      client_version: APP_VERSION,
      os_version: `${os.type()} ${os.release()}`,
      metadata: {
        architecture: os.arch(),
        hostname: os.hostname(),
        runtime: "electron-windows",
      },
    }),
  });

  if (!response.ok) {
    const detail = await response.text();
    throw new Error(`Pairing failed (${response.status}): ${detail.slice(0, 400)}`);
  }
  return (await response.json()) as PairingClaimResult;
}
