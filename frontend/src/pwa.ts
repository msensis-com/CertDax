// Registers the CertDax service worker so the dashboard can be installed
// as a PWA and keep working (app shell) when the network drops.
//
// Update strategy: nginx serves /sw.js with no-cache, so the browser
// re-fetches it on every navigation and installs a new worker when it
// changes. We let the new worker activate in the background; it starts
// serving the fresh build on the next natural navigation. We deliberately
// do NOT force a window.location.reload() on controllerchange — that
// classic pattern causes a jarring reload (and can momentarily wipe UI
// such as the "update available" banner) right after a deploy.

export function registerServiceWorker(): void {
  if (!('serviceWorker' in navigator)) return;
  // Avoid registering in dev (vite serves on http and the SW would cache
  // the dev shell); only register for the real app under https or the
  // production preview.
  if (import.meta.env.DEV) return;

  window.addEventListener('load', () => {
    navigator.serviceWorker
      .register('/sw.js', { scope: '/' })
      .then((registration) => {
        registration.addEventListener('updatefound', () => {
          const installing = registration.installing;
          if (!installing) return;
          installing.addEventListener('statechange', () => {
            if (installing.state === 'installed' && navigator.serviceWorker.controller) {
              // A new version is ready while an old one controls the page.
              // Activate it in the background so the next navigation serves
              // the fresh build — without forcing a reload of the current
              // page.
              installing.postMessage('SKIP_WAITING');
            }
          });
        });
      })
      .catch(() => {
        /* Registration failures are non-fatal; the app still works online. */
      });
  });
}
