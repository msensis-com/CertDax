import { FormEvent, ReactNode, useEffect, useRef, useState } from 'react';
import { Lock, AlertCircle, ShieldCheck } from 'lucide-react';
import api from '../services/api';
import {
  clearAuditUnlockToken,
  getAuditUnlockToken,
  onAuditUnlockChange,
  setAuditUnlockToken,
} from '../services/auditUnlock';

// 5 minutes of no mouse/keyboard/scroll activity locks the page back.
const IDLE_LIMIT_MS = 5 * 60 * 1000;
// While the user is active we refresh the unlock token periodically so
// the server-side TTL keeps pace. A bit shorter than IDLE_LIMIT_MS so
// the refresh always lands while the token is still valid.
const REFRESH_INTERVAL_MS = 60 * 1000;
const ACTIVITY_EVENTS: (keyof DocumentEventMap)[] = [
  'mousemove',
  'mousedown',
  'keydown',
  'scroll',
  'touchstart',
  'wheel',
];

interface AuditUnlockGateProps {
  children: ReactNode;
}

/**
 * Gates the Audit Log page behind a password re-prompt and a 5-minute
 * idle timer.
 *
 * - Locked by default on every mount, so navigating away and coming back
 *   re-arms automatically.
 * - While the user is active (mouse/scroll/key) the unlock token is
 *   refreshed once a minute; once activity stops, the token expires
 *   server-side within 5 minutes and the UI re-locks.
 */
export default function AuditUnlockGate({ children }: AuditUnlockGateProps) {
  const [unlocked, setUnlocked] = useState<boolean>(() => !!getAuditUnlockToken());
  const [password, setPassword] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');
  const lastActivityRef = useRef<number>(Date.now());

  // Always lock on mount and clear on unmount, so leaving the page
  // forces a fresh password prompt next time.
  useEffect(() => {
    clearAuditUnlockToken();
    setUnlocked(false);
    return () => clearAuditUnlockToken();
  }, []);

  // Keep React state in sync if anything else (axios interceptor on 401)
  // clears the token while we're on this page.
  useEffect(() => {
    return onAuditUnlockChange((tok) => setUnlocked(!!tok));
  }, []);

  // Idle + refresh loop. Only runs while unlocked.
  useEffect(() => {
    if (!unlocked) return;

    lastActivityRef.current = Date.now();
    const onActivity = () => {
      lastActivityRef.current = Date.now();
    };
    ACTIVITY_EVENTS.forEach((ev) =>
      window.addEventListener(ev, onActivity, { passive: true }),
    );

    const idleTimer = window.setInterval(() => {
      if (Date.now() - lastActivityRef.current >= IDLE_LIMIT_MS) {
        clearAuditUnlockToken();
        setUnlocked(false);
      }
    }, 15 * 1000);

    const refreshTimer = window.setInterval(async () => {
      // Only refresh if the user has been active in the last interval —
      // otherwise let the token expire server-side.
      if (Date.now() - lastActivityRef.current >= IDLE_LIMIT_MS) return;
      try {
        const { data } = await api.post<{ token: string; expires_in: number }>(
          '/auth/audit-unlock/refresh',
        );
        setAuditUnlockToken(data.token, data.expires_in);
      } catch {
        // The 401 interceptor already cleared the token; the gate will
        // re-render the password screen.
      }
    }, REFRESH_INTERVAL_MS);

    return () => {
      ACTIVITY_EVENTS.forEach((ev) =>
        window.removeEventListener(ev, onActivity),
      );
      window.clearInterval(idleTimer);
      window.clearInterval(refreshTimer);
    };
  }, [unlocked]);

  async function handleUnlock(e: FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setError('');
    try {
      const { data } = await api.post<{ token: string; expires_in: number }>(
        '/auth/audit-unlock',
        { password },
      );
      setAuditUnlockToken(data.token, data.expires_in);
      setPassword('');
      setUnlocked(true);
    } catch (err: unknown) {
      const detail =
        (err as { response?: { data?: { detail?: string } } }).response?.data?.detail ||
        'Could not verify password.';
      setError(detail);
    } finally {
      setSubmitting(false);
    }
  }

  if (unlocked) {
    return <>{children}</>;
  }

  return (
    <div className="max-w-md mx-auto mt-12">
      <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-6">
        <div className="flex items-center gap-3 mb-2">
          <div className="w-10 h-10 rounded-lg bg-emerald-50 flex items-center justify-center shrink-0">
            <Lock className="w-5 h-5 text-emerald-600" />
          </div>
          <div>
            <h1 className="text-lg font-semibold text-slate-900">Audit log locked</h1>
            <p className="text-xs text-slate-500">
              Re-enter your password to view security-sensitive activity.
            </p>
          </div>
        </div>
        <form onSubmit={handleUnlock} className="mt-4 space-y-3">
          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">
              Password
            </label>
            <input
              type="password"
              autoFocus
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500"
              disabled={submitting}
              required
            />
          </div>
          {error && (
            <div className="flex items-start gap-2 bg-red-50 border border-red-200 text-red-800 px-3 py-2 rounded-lg text-xs">
              <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
              <span>{error}</span>
            </div>
          )}
          <button
            type="submit"
            disabled={submitting || !password}
            className="w-full flex items-center justify-center gap-2 bg-emerald-500 hover:bg-emerald-600 disabled:opacity-60 text-white px-4 py-2 rounded-lg text-sm font-medium transition-colors"
          >
            <ShieldCheck className="w-4 h-4" />
            {submitting ? 'Verifying…' : 'Unlock audit log'}
          </button>
          <p className="text-[11px] text-slate-400 text-center">
            The page re-locks automatically after 5 minutes of inactivity.
          </p>
        </form>
      </div>
    </div>
  );
}
