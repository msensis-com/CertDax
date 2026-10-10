// Remembers where the user was heading when they hit a logged-out /
// session-expired wall, so the login flow can land them there afterwards.
//
// Used for notification deep-links: tapping a push notification opens, say,
// /self-signed/42; if the user still has to log in, we stash that path and
// navigate to it once authentication (password, passkey or OIDC) completes.
// sessionStorage is used on purpose — it survives the OIDC redirect round-trip
// within the same tab, unlike a query parameter the IdP would drop.

const KEY = 'certdax-post-login-redirect';

/** Only same-origin in-app paths are ever stored or returned. */
function isSafeInternalPath(path: string | null | undefined): path is string {
  return (
    !!path &&
    path.startsWith('/') &&
    !path.startsWith('//') &&
    !path.startsWith('/login') &&
    !path.startsWith('/setup') &&
    !path.startsWith('/reset-password')
  );
}

/** Remember an intended destination before bouncing the user to login. */
export function stashRedirect(path: string): void {
  if (!isSafeInternalPath(path) || path === '/') return;
  try {
    sessionStorage.setItem(KEY, path);
  } catch {
    /* storage unavailable — just skip */
  }
}

/** Consume the stored destination (if any and safe), clearing it. */
export function takeRedirect(): string | null {
  try {
    const path = sessionStorage.getItem(KEY);
    if (path) sessionStorage.removeItem(KEY);
    return isSafeInternalPath(path) ? path : null;
  } catch {
    return null;
  }
}
