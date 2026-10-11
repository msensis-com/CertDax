/*
 * CertDax service worker.
 *
 * Goal: make the dashboard installable and usable as an offline-capable
 * PWA without ever interfering with the security-sensitive surfaces of
 * the app. Design rules:
 *
 *   * ONLY same-origin GET requests are ever touched. Cross-origin,
 *     POST/PUT/DELETE, etc. always go straight to the network.
 *   * API, auth, ACME, OpenBao and health paths are NEVER cached or
 *     intercepted — they must always hit the live backend so that
 *     session state, mTLS and CSRF behaviour are unchanged offline-mode
 *     caching could leak stale authenticated data, so we deliberately
 *     avoid it.
 *   * Navigation requests are network-first (so a freshly deployed
 *     index.html + hashed bundles load immediately), falling back to the
 *     cached app shell when the device is offline.
 *   * Hashed build assets (/assets/*) and static icons use
 *     stale-while-revalidate: instant from cache, refreshed in the
 *     background.
 */

const VERSION = 'v3';
const SHELL_CACHE = `certdax-shell-${VERSION}`;
const ASSET_CACHE = `certdax-assets-${VERSION}`;
const SHELL_URL = '/index.html';

// Paths that must always bypass the service worker and hit the network.
const NETWORK_ONLY_PREFIXES = [
  '/api/',
  '/openbao/',
  '/v1/',
  '/acme-dns/',
  // `/version` and `/version/check` drive the "update available" banner and
  // must never be served from (or shadowed by) the cache.
  '/version',
  '/health',
];
const NETWORK_ONLY_EXACT = [];

function isNetworkOnly(url) {
  if (NETWORK_ONLY_EXACT.includes(url.pathname)) return true;
  return NETWORK_ONLY_PREFIXES.some((p) => url.pathname.startsWith(p));
}

const OFFLINE_HTML = `<!DOCTYPE html>
<html lang="en"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>CertDax — Offline</title>
<style>
  body{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;
       font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:#1a3d2e;color:#f8fafc}
  .box{text-align:center;padding:2rem;max-width:22rem}
  h1{font-size:1.25rem;margin:.5rem 0}
  p{opacity:.8;line-height:1.5}
  button{margin-top:1.25rem;padding:.6rem 1.2rem;border:0;border-radius:.5rem;
         background:#f8fafc;color:#1a3d2e;font-weight:600;cursor:pointer}
</style></head>
<body><div class="box">
  <h1>You're offline</h1>
  <p>CertDax needs a network connection to reach its backend. Reconnect and try again.</p>
  <button onclick="location.reload()">Retry</button>
</div></body></html>`;

self.addEventListener('install', (event) => {
  event.waitUntil(
    (async () => {
      const cache = await caches.open(SHELL_CACHE);
      try {
        await cache.add(new Request(SHELL_URL, { cache: 'reload' }));
      } catch (_) {
        /* Shell will be cached on first successful navigation instead. */
      }
      await self.skipWaiting();
    })()
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    (async () => {
      const keys = await caches.keys();
      await Promise.all(
        keys
          .filter((k) => k.startsWith('certdax-') && k !== SHELL_CACHE && k !== ASSET_CACHE)
          .map((k) => caches.delete(k))
      );
      await self.clients.claim();
    })()
  );
});

// Allow the page to trigger an immediate activation after an update.
self.addEventListener('message', (event) => {
  if (event.data === 'SKIP_WAITING') self.skipWaiting();
});

// --- Web Push -------------------------------------------------------------
// A push arrives even when no CertDax tab is open. The payload is the JSON
// object the backend sends (title / body / url / tag / type).
self.addEventListener('push', (event) => {
  let data = {};
  try {
    data = event.data ? event.data.json() : {};
  } catch (_) {
    data = { title: 'CertDax', body: event.data ? event.data.text() : '' };
  }
  const title = data.title || 'CertDax';
  const options = {
    body: data.body || '',
    icon: '/icon-192.png',
    badge: '/badge-96.png',
    tag: data.tag || 'certdax',
    // Mark the notification as alerting (vibration) and re-alert when a new
    // one replaces an existing tag. Besides the buzz on the phone, this nudges
    // Wear OS to treat it as important and bridge it to a paired smartwatch,
    // which it tends to skip for silent/low-priority web notifications.
    renotify: true,
    vibrate: [200, 100, 200],
    data: { url: data.url || '/' },
    timestamp: Date.now(),
  };
  event.waitUntil(
    (async () => {
      await self.registration.showNotification(title, options);
      // Reflect a badge on the installed app icon while the app is fully
      // closed. Use the server-supplied unread count when present, otherwise
      // a neutral badge/dot. The app window reconciles the exact number on
      // its next poll. Never let a badging failure drop the notification.
      try {
        if ('setAppBadge' in navigator) {
          const n = typeof data.badge_count === 'number' ? data.badge_count : undefined;
          await navigator.setAppBadge(n);
        }
      } catch (_) {
        /* badging unsupported — ignore */
      }
    })()
  );
});

// Focus an existing CertDax window (navigating it to the deep link) or
// open a new one when the user taps a push notification.
self.addEventListener('notificationclick', (event) => {
  event.notification.close();
  const rawTarget = (event.notification.data && event.notification.data.url) || '/';
  // Resolve against our own origin so navigate()/openWindow() always get an
  // absolute, same-origin URL.
  const targetUrl = new URL(rawTarget, self.location.origin);
  event.waitUntil(
    (async () => {
      const allClients = await self.clients.matchAll({
        type: 'window',
        includeUncontrolled: true,
      });
      // Reuse an existing same-origin window: focus it and route it to the
      // deep link. WindowClient.navigate() is unreliable across browsers
      // (notably Firefox, where it rejects on uncontrolled clients), so on
      // failure we postMessage the target and let the app route client-side.
      for (const client of allClients) {
        let sameOrigin = false;
        try {
          sameOrigin = new URL(client.url).origin === targetUrl.origin;
        } catch (_) {
          sameOrigin = false;
        }
        if (!sameOrigin) continue;
        try { await client.focus(); } catch (_) { /* ignore */ }
        let navigated = false;
        if ('navigate' in client) {
          try {
            await client.navigate(targetUrl.href);
            navigated = true;
          } catch (_) { /* fall back to a client-side navigation message */ }
        }
        if (!navigated) {
          try {
            client.postMessage({
              type: 'notification-navigate',
              url: targetUrl.pathname + targetUrl.search,
            });
          } catch (_) { /* ignore */ }
        }
        return;
      }
      if (self.clients.openWindow) {
        await self.clients.openWindow(targetUrl.href);
      }
    })()
  );
});

async function networkFirstNavigation(request) {
  const cache = await caches.open(SHELL_CACHE);
  try {
    const response = await fetch(request);
    if (response && response.ok) {
      cache.put(SHELL_URL, response.clone());
    }
    return response;
  } catch (_) {
    const cached = (await cache.match(SHELL_URL)) || (await cache.match(request));
    if (cached) return cached;
    return new Response(OFFLINE_HTML, {
      headers: { 'Content-Type': 'text/html; charset=utf-8' },
      status: 503,
      statusText: 'Offline',
    });
  }
}

async function staleWhileRevalidate(request) {
  const cache = await caches.open(ASSET_CACHE);
  const cached = await cache.match(request);
  const network = fetch(request)
    .then((response) => {
      if (response && response.ok && response.type === 'basic') {
        cache.put(request, response.clone());
      }
      return response;
    })
    .catch(() => undefined);
  return cached || (await network) || Response.error();
}

self.addEventListener('fetch', (event) => {
  const { request } = event;
  if (request.method !== 'GET') return;

  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;
  if (isNetworkOnly(url)) return;

  // Never intercept worker scripts or ES modules (.mjs). The browser enforces
  // strict MIME checking on module scripts/workers, and a service-worker
  // mediated (or cached) response can fail that check — this broke the
  // pdf.js worker ("ServiceWorker intercepted the request and encountered an
  // unexpected error"). Let these always go straight to the network.
  if (
    request.destination === 'worker' ||
    request.destination === 'sharedworker' ||
    url.pathname.endsWith('.mjs')
  ) {
    return;
  }

  if (request.mode === 'navigate') {
    event.respondWith(networkFirstNavigation(request));
    return;
  }

  if (url.pathname.startsWith('/assets/') || /\.(?:js|css|png|svg|ico|webmanifest|woff2?)$/.test(url.pathname)) {
    event.respondWith(staleWhileRevalidate(request));
  }
});
