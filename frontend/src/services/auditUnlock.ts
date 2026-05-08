// Module-level store for the short-lived "audit unlock" token. The token
// is required by the backend for every /audit-logs and /openbao-events
// call. It lives only in memory: refreshing the page or leaving the audit
// route clears it, which is exactly the behaviour we want.

type Listener = (token: string | null) => void;

let token: string | null = null;
let expiresAt: number | null = null; // epoch ms
const listeners = new Set<Listener>();

export function getAuditUnlockToken(): string | null {
  if (token && expiresAt && Date.now() >= expiresAt) {
    token = null;
    expiresAt = null;
  }
  return token;
}

export function setAuditUnlockToken(newToken: string | null, ttlSeconds = 0): void {
  token = newToken;
  expiresAt = newToken && ttlSeconds > 0 ? Date.now() + ttlSeconds * 1000 : null;
  listeners.forEach((l) => l(token));
}

export function clearAuditUnlockToken(): void {
  setAuditUnlockToken(null);
}

export function onAuditUnlockChange(l: Listener): () => void {
  listeners.add(l);
  return () => listeners.delete(l);
}
