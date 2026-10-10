// Browser Web Push subscription helpers. These talk to the CertDax
// service worker (registered in pwa.ts) and the /notifications/push API so
// the server can deliver certificate alerts even when no tab is open.

import api from './api';

function urlBase64ToUint8Array(base64String: string): Uint8Array<ArrayBuffer> {
  const padding = '='.repeat((4 - (base64String.length % 4)) % 4);
  const base64 = (base64String + padding).replace(/-/g, '+').replace(/_/g, '/');
  const raw = window.atob(base64);
  const buffer = new ArrayBuffer(raw.length);
  const output = new Uint8Array(buffer);
  for (let i = 0; i < raw.length; i += 1) output[i] = raw.charCodeAt(i);
  return output;
}

export function isPushSupported(): boolean {
  return (
    'serviceWorker' in navigator &&
    'PushManager' in window &&
    'Notification' in window
  );
}

/**
 * Ensure the current browser is subscribed to push and the server knows
 * about it. Idempotent and best-effort: resolves to false (never throws)
 * when push is unavailable, permission is missing, or the server has push
 * disabled.
 */
export async function subscribeToPush(): Promise<boolean> {
  try {
    if (!isPushSupported()) return false;
    if (Notification.permission !== 'granted') return false;

    const registration = await navigator.serviceWorker.getRegistration();
    if (!registration) return false;

    const { data } = await api.get('/notifications/push/public-key');
    if (!data?.enabled || !data?.public_key) return false;

    let subscription = await registration.pushManager.getSubscription();
    if (!subscription) {
      subscription = await registration.pushManager.subscribe({
        userVisibleOnly: true,
        applicationServerKey: urlBase64ToUint8Array(data.public_key),
      });
    }

    const json = subscription.toJSON();
    if (!json.endpoint || !json.keys?.p256dh || !json.keys?.auth) return false;

    await api.post('/notifications/push/subscribe', {
      endpoint: json.endpoint,
      keys: { p256dh: json.keys.p256dh, auth: json.keys.auth },
    });
    return true;
  } catch {
    return false;
  }
}

/** Remove this browser's push subscription locally and on the server. */
export async function unsubscribeFromPush(): Promise<void> {
  try {
    if (!isPushSupported()) return;
    const registration = await navigator.serviceWorker.getRegistration();
    const subscription = await registration?.pushManager.getSubscription();
    if (!subscription) return;
    const endpoint = subscription.endpoint;
    await subscription.unsubscribe();
    await api.post('/notifications/push/unsubscribe', { endpoint });
  } catch {
    /* best-effort */
  }
}

/**
 * Reflect the unread-notification count on the installed app icon via the
 * Badging API. Platforms that support counts (e.g. desktop Chrome) show the
 * number; Android launchers generally show a neutral dot. A count of 0 clears
 * the badge. No-op and never throws when badging is unsupported.
 */
export function setAppBadge(count: number): void {
  try {
    const nav = navigator as Navigator & {
      setAppBadge?: (n?: number) => Promise<void>;
      clearAppBadge?: () => Promise<void>;
    };
    if (count > 0) {
      nav.setAppBadge?.(count).catch(() => {});
    } else {
      nav.clearAppBadge?.().catch(() => {});
    }
  } catch {
    /* badging unsupported — ignore */
  }
}
