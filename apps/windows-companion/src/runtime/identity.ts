import { randomUUID } from "node:crypto";
import { mkdir, readFile, writeFile } from "node:fs/promises";
import path from "node:path";
import { safeStorage } from "electron";
import type { StoredIdentity } from "./types";
import { DEFAULT_API_BASE_URL } from "./config";

interface SecretEnvelope {
  encryptedSecretBase64: string;
}

export class IdentityStore {
  private readonly identityPath: string;
  private readonly secretPath: string;

  constructor(private readonly dataDir: string) {
    this.identityPath = path.join(dataDir, "identity.json");
    this.secretPath = path.join(dataDir, "device-secret.json");
  }

  async loadIdentity(): Promise<StoredIdentity> {
    await mkdir(this.dataDir, { recursive: true });
    try {
      const parsed = JSON.parse(await readFile(this.identityPath, "utf8")) as StoredIdentity;
      return {
        ...parsed,
        apiBaseUrl: parsed.apiBaseUrl || DEFAULT_API_BASE_URL,
      };
    } catch {
      const created: StoredIdentity = {
        deviceKey: `windows-${randomUUID()}`,
        apiBaseUrl: DEFAULT_API_BASE_URL,
        createdAt: new Date().toISOString(),
      };
      await this.saveIdentity(created);
      return created;
    }
  }

  async saveIdentity(identity: StoredIdentity): Promise<void> {
    await mkdir(this.dataDir, { recursive: true });
    await writeFile(this.identityPath, JSON.stringify(identity, null, 2), {
      encoding: "utf8",
      mode: 0o600,
    });
  }

  async saveSecret(secret: string): Promise<void> {
    if (!safeStorage.isEncryptionAvailable()) {
      throw new Error("Windows secure credential encryption is unavailable.");
    }
    const encrypted = safeStorage.encryptString(secret);
    const envelope: SecretEnvelope = {
      encryptedSecretBase64: encrypted.toString("base64"),
    };
    await writeFile(this.secretPath, JSON.stringify(envelope), {
      encoding: "utf8",
      mode: 0o600,
    });
  }

  async loadSecret(): Promise<string | null> {
    try {
      const envelope = JSON.parse(await readFile(this.secretPath, "utf8")) as SecretEnvelope;
      if (!envelope.encryptedSecretBase64) {
        return null;
      }
      const encrypted = Buffer.from(envelope.encryptedSecretBase64, "base64");
      return safeStorage.decryptString(encrypted);
    } catch {
      return null;
    }
  }

  async clearPairing(identity: StoredIdentity): Promise<StoredIdentity> {
    const clean: StoredIdentity = {
      deviceKey: identity.deviceKey,
      apiBaseUrl: identity.apiBaseUrl,
      createdAt: identity.createdAt,
    };
    await this.saveIdentity(clean);
    await writeFile(this.secretPath, JSON.stringify({ encryptedSecretBase64: "" }), {
      encoding: "utf8",
      mode: 0o600,
    });
    return clean;
  }
}
