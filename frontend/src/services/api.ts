import axios from 'axios';
import { clearAuditUnlockToken, getAuditUnlockToken } from './auditUnlock';
import { stashRedirect } from './postLoginRedirect';

const api = axios.create({
  baseURL: '/api',
  timeout: 10000,
});

// URL prefixes that require the audit-unlock token in addition to the
// regular session bearer. The frontend AuditLog page seeds the token via
// setAuditUnlockToken() after a successful password re-auth.
const AUDIT_UNLOCK_PREFIXES = [
  '/audit-logs',
  '/openbao-events',
  '/auth/audit-unlock/refresh',
];

function needsAuditUnlock(url: string): boolean {
  return AUDIT_UNLOCK_PREFIXES.some((p) => url.startsWith(p));
}

api.interceptors.request.use((config) => {
  // Respect an Authorization header explicitly set on the request — e.g. the
  // short-lived totp_pending / interim token used during the login flow.
  // Only fall back to the stored session token when none was provided, so a
  // lingering full session token can't override the interim token (which the
  // totp_pending endpoints would reject with "Invalid token for this action").
  if (!config.headers.Authorization) {
    const token = localStorage.getItem('token');
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
  }
  const url = config.url || '';
  if (needsAuditUnlock(url)) {
    const unlock = getAuditUnlockToken();
    if (unlock) {
      config.headers['X-Audit-Unlock'] = unlock;
    }
  }
  return config;
});

api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      const url = error.config?.url || '';
      // 401s on audit endpoints mean the unlock token is missing or
      // expired — we must NOT bounce the user to /login; the AuditLog
      // page handles re-prompting for the password locally.
      const auditUnlockRequired =
        error.response?.headers?.['x-audit-unlock-required'] === '1' ||
        needsAuditUnlock(url);
      if (auditUnlockRequired) {
        clearAuditUnlockToken();
        return Promise.reject(error);
      }
      if (!url.startsWith('/auth/') && !url.startsWith('/setup/')) {
        localStorage.removeItem('token');
        // Preserve the current location so the user returns here after a
        // mid-session expiry (e.g. an open notification deep-link).
        stashRedirect(window.location.pathname + window.location.search);
        window.location.href = '/login';
      }
    }
    return Promise.reject(error);
  }
);

export default api;
