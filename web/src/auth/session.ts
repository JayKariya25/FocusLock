/**
 * The login JWT lives in sessionStorage: it survives a reload but is gone when the tab or
 * browser closes. Exposed as an external store for useSyncExternalStore.
 */

export interface Session {
  token: string;
  expiresAt: string;
}

const KEY = "focuslock.session";
const listeners = new Set<() => void>();
let cachedRaw: string | null = null;
let cached: Session | null = null;

export function getSession(): Session | null {
  const raw = sessionStorage.getItem(KEY);
  if (raw !== cachedRaw) {
    cachedRaw = raw;
    try {
      cached = raw ? (JSON.parse(raw) as Session) : null;
    } catch {
      cached = null;
    }
  }
  // Pure on purpose (it runs during render): an expired session just reads as "none".
  return cached && Date.parse(cached.expiresAt) > Date.now() ? cached : null;
}

/** True when the tab still holds a session that has expired (to explain the logout). */
export function hasExpiredSession(): boolean {
  return getSession() === null && (expiredFlag || cached !== null);
}

let expiredFlag = false;

export function setSession(session: Session): void {
  expiredFlag = false;
  sessionStorage.setItem(KEY, JSON.stringify(session));
  emit();
}

export function clearSession(reason: "expired" | "logout" = "logout"): void {
  expiredFlag = reason === "expired";
  sessionStorage.removeItem(KEY);
  emit();
}

export function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

function emit(): void {
  for (const l of listeners) l();
}
