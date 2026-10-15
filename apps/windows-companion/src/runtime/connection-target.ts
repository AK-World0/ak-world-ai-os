import type { StoredIdentity } from "./types";

export function identityForConnectionTarget(identity: StoredIdentity, target: unknown): StoredIdentity {
  if (target !== "staging" && target !== "candidate") throw new Error("Choose an available connection.");
  const current = new URL(identity.apiBaseUrl);
  if (current.protocol !== "https:" || current.hostname !== "staging.akworldservice.com" ||
      current.username || current.password || current.search || current.hash ||
      !["", "443", "8443"].includes(current.port) ||
      current.pathname.replace(/\/+$/, "") !== "/api/v1") {
    throw new Error("This device uses a different server. Its saved connection was preserved.");
  }
  return { ...identity, apiBaseUrl: target === "candidate"
    ? "https://staging.akworldservice.com:8443/api/v1"
    : "https://staging.akworldservice.com/api/v1" };
}

export function requireConnectionHealth(target: unknown, status: unknown, marker: string | null): void {
  if (target !== "staging" && target !== "candidate") throw new Error("Unknown connection.");
  if (status !== "ready" || (target === "candidate" && marker !== "3a316e3")) {
    throw new Error("Selected server is not ready. Existing connection was preserved.");
  }
}
