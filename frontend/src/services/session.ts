// Client-side session expiry watchdog.
//
// The dashboard JWT carries an absolute ``exp`` claim (set server-side
// via ``JWT_EXPIRY_MINUTES``, default 60 minutes). Once that timestamp
// is reached the backend will reject any further request with HTTP
// 401, and the axios response interceptor will bounce the user to
// ``/login``. That alone leaves a window where an idle browser tab
// keeps showing the dashboard until the user clicks something — at
// which point the next API call fails. To avoid that confusing state
// we run a lightweight client-side timer that proactively logs the
// user out the moment the token's ``exp`` is reached.
//
// We deliberately do NOT extend the session on activity: the policy
// is "max one hour, then log in again", not a sliding idle timeout.

let timerId: number | null = null;

function decodeExp(token: string): number | null {
  // JWT payload is the middle base64url-encoded segment. We don't
  // verify the signature here — the backend is the source of truth;
  // this is purely a UX hint for when to stop trusting the token.
  const parts = token.split('.');
  if (parts.length !== 3) return null;
  try {
    const payloadJson = atob(parts[1].replace(/-/g, '+').replace(/_/g, '/'));
    const payload = JSON.parse(payloadJson);
    return typeof payload.exp === 'number' ? payload.exp : null;
  } catch {
    return null;
  }
}

function expireNow(): void {
  localStorage.removeItem('token');
  // Hard navigate so any in-memory React state (selected items,
  // modal stacks, …) is reset and we don't render protected pages
  // for a brief flash before the route guard kicks in.
  if (window.location.pathname !== '/login') {
    window.location.href = '/login';
  }
}

/**
 * Schedule an automatic logout when the current JWT expires. Safe to
 * call multiple times — any existing timer is cleared first. Call
 * this on app start and after every successful login.
 */
export function scheduleSessionExpiry(): void {
  if (timerId !== null) {
    window.clearTimeout(timerId);
    timerId = null;
  }
  const token = localStorage.getItem('token');
  if (!token) return;
  const exp = decodeExp(token);
  if (exp === null) return;
  const msUntilExpiry = exp * 1000 - Date.now();
  if (msUntilExpiry <= 0) {
    expireNow();
    return;
  }
  // setTimeout is capped at ~24.8 days (signed 32-bit ms); our
  // session is at most a few hours so we're well within range.
  timerId = window.setTimeout(expireNow, msUntilExpiry);
}
