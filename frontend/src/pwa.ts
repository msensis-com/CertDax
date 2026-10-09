// Registers the CertDax service worker so the dashboard can be installed
// as a PWA and keep working (app shell) when the network drops.
//
// Update strategy: nginx serves /sw.js with no-cache, so the browser
// re-fetches it on every navigation. When a new worker is found we let
// it take over immediately and reload the page once so users always run
// the freshly deployed build.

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
              // A new version is ready and an old one is controlling the
              // page — activate it right away.
              installing.postMessage('SKIP_WAITING');
            }
          });
        });
      })
      .catch(() => {
        /* Registration failures are non-fatal; the app still works online. */
      });

    let reloading = false;
    navigator.serviceWorker.addEventListener('controllerchange', () => {
      if (reloading) return;
      reloading = true;
      window.location.reload();
    });
  });
}
