import { Outlet, NavLink, useNavigate, useLocation, Link } from 'react-router-dom';
import { useEffect, useState, useRef } from 'react';
import { createPortal } from 'react-dom';
import {
  LayoutDashboard,
  ShieldCheck,
  Server,
  Upload,
  LogOut,
  Lock,
  Monitor,
  FileLock2,
  Users,
  Settings,
  ChevronDown,
  FolderTree,
  Key,
  Menu,
  X,
  Container,
  FileText,
  History,
  ScrollText,
  Sun,
  Moon,
  AlertTriangle,
  Loader2,
} from 'lucide-react';
import api from '../services/api';
import type { User } from '../types';
import NotificationBell from './NotificationBell';
import { useTheme } from '../theme';

// Compact light/dark toggle rendered in the topbar next to the
// notification bell. The icon represents the *target* mode (Sun
// when currently dark, Moon when currently light) so it reads as
// "click here to switch to that mode".
function ThemeToggle() {
  const { theme, toggle } = useTheme();
  const dark = theme === 'dark';
  return (
    <button
      type="button"
      onClick={toggle}
      className="p-2 rounded-lg text-slate-500 hover:bg-slate-100 hover:text-slate-700 transition-colors"
      title={dark ? 'Switch to light mode' : 'Switch to dark mode'}
      aria-label="Toggle theme"
    >
      {dark ? <Sun className="w-5 h-5" /> : <Moon className="w-5 h-5" />}
    </button>
  );
}

const navItems = [
  { to: '/', icon: LayoutDashboard, label: 'Dashboard' },
  { to: '/certificates', icon: ShieldCheck, label: 'Certificates' },
  { to: '/providers', icon: Server, label: 'Providers' },
  { to: '/agents', icon: Monitor, label: 'Agents' },
  { to: '/agent-logs', icon: ScrollText, label: 'Agent Logs' },
  { to: '/agent-groups', icon: FolderTree, label: 'Agent Groups' },
  { to: '/k8s-operators', icon: Container, label: 'K8s Operators' },
  { to: '/deployments', icon: Upload, label: 'Deployments' },
  { to: '/self-signed', icon: FileLock2, label: 'Self-Signed' },
  { to: '/api-keys', icon: Key, label: 'API' },
];

export default function Layout() {
  const navigate = useNavigate();
  const location = useLocation();
  const [currentUser, setCurrentUser] = useState<User | null>(null);
  const [showProfileMenu, setShowProfileMenu] = useState(false);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [appVersion, setAppVersion] = useState<string | null>(null);
  const [updateInfo, setUpdateInfo] = useState<{
    latest: string;
    release_url: string;
    release_name?: string;
    release_notes?: string;
    self_update_available?: boolean;
    security_patch_recommended?: boolean;
    security_notice?: string;
  } | null>(null);
  const [serverOnline, setServerOnline] = useState<boolean | null>(null);
  const [showReleaseModal, setShowReleaseModal] = useState(false);
  const [updateJob, setUpdateJob] = useState<{
    state: string;
    step?: string;
    log?: string[];
    error?: string;
  } | null>(null);
  // Mirror of updateJob for the health-reconnect effect (which only closes
  // over state once). Lets that effect know whether an in-UI self-update is
  // active so it doesn't reload the page out from under the progress modal.
  const updateJobRef = useRef(updateJob);
  useEffect(() => { updateJobRef.current = updateJob; }, [updateJob]);
  // True while an update started from this UI is in flight. It suppresses the
  // health-reconnect auto-reload so the modal's own completion flow owns the
  // single reload — the stack goes offline and returns mid-update, and we must
  // not reload before the new version has actually been pulled and applied.
  const updateActiveRef = useRef(false);
  // `started_at` of the job we started, used to anchor status polling to that
  // exact job. The updater keeps its last job in memory, so without this a
  // stale 'success'/'failed' from a previous run (or a transient first poll)
  // could be mistaken for this update finishing and reload the page early.
  const jobStartedAtRef = useRef<number | null>(null);
  const menuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    api.get('/auth/me').then(({ data }) => {
      setCurrentUser(data);
    }).catch(() => {});
    fetch('/version').then(r => r.json()).then(d => setAppVersion(d.version)).catch(() => {});
    fetch('/version/check').then(r => r.json()).then(d => {
      if (d.update_available) {
        setUpdateInfo({
          latest: d.latest,
          release_url: d.release_url,
          release_name: d.release_name || '',
          release_notes: d.release_notes || '',
          self_update_available: !!d.self_update_available,
          security_patch_recommended: !!d.security_patch_recommended,
          security_notice: d.security_notice || '',
        });
      }
    }).catch(() => {});
  }, []);

  useEffect(() => {
    const checkHealth = () => {
      fetch('/health').then(r => {
        const online = r.ok;
        setServerOnline(prev => {
          // Server came back online (or first successful check after a failure):
          // re-fetch version. If it changed, the backend was upgraded; reload
          // the page so the frontend bundle is refreshed too.
          if (online && prev === false) {
            fetch('/version')
              .then(res => res.json())
              .then(d => {
                setAppVersion(current => {
                  if (current && d.version && current !== d.version) {
                    // Don't reload while a self-update started here is in
                    // flight — the update modal owns the single reload once the
                    // job actually completes, so its live output stays visible
                    // and the page never reloads before the update is applied.
                    const job = updateJobRef.current?.state;
                    if (!updateActiveRef.current && job !== 'running' && job !== 'success') {
                      window.location.reload();
                    }
                  }
                  return d.version;
                });
              })
              .catch(() => {});
            // Also re-check for upstream updates after an upgrade.
            fetch('/version/check')
              .then(res => res.json())
              .then(d => {
                if (d.update_available) {
                  setUpdateInfo({
                    latest: d.latest,
                    release_url: d.release_url,
                    release_name: d.release_name || '',
                    release_notes: d.release_notes || '',
                    self_update_available: !!d.self_update_available,
                    security_patch_recommended: !!d.security_patch_recommended,
                    security_notice: d.security_notice || '',
                  });
                } else {
                  setUpdateInfo(null);
                }
              })
              .catch(() => {});
          }
          return online;
        });
      }).catch(() => setServerOnline(false));
    };
    checkHealth();
    const interval = setInterval(checkHealth, 5000);
    return () => clearInterval(interval);
  }, []);

  useEffect(() => {
    const handleProfileUpdate = (e: Event) => {
      setCurrentUser((e as CustomEvent).detail);
    };
    window.addEventListener('profile-updated', handleProfileUpdate);
    return () => window.removeEventListener('profile-updated', handleProfileUpdate);
  }, []);

  // Client-side navigation requested by the service worker when a push
  // notification is tapped and WindowClient.navigate() isn't available/allowed
  // (e.g. Firefox). Keeps the SPA in-app instead of forcing a full reload.
  useEffect(() => {
    if (!('serviceWorker' in navigator)) return;
    const onMessage = (e: MessageEvent) => {
      const data = e.data as { type?: string; url?: string } | null;
      if (data?.type === 'notification-navigate' && typeof data.url === 'string') {
        navigate(data.url);
      }
    };
    navigator.serviceWorker.addEventListener('message', onMessage);
    return () => navigator.serviceWorker.removeEventListener('message', onMessage);
  }, [navigate]);

  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) {
        setShowProfileMenu(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  // Close sidebar on navigation (mobile)
  useEffect(() => {
    setSidebarOpen(false);
  }, [location.pathname]);

  const handleLogout = () => {
    localStorage.removeItem('token');
    navigate('/login');
  };

  const startUpdate = async () => {
    updateActiveRef.current = true;
    jobStartedAtRef.current = null;
    setUpdateJob({ state: 'running', step: 'starting', log: [] });
    try {
      const { data } = await api.post('/system/update');
      // Anchor polling to the job we just started (the updater returns the
      // fresh job snapshot, including its started_at).
      if (data && data.started_at != null) jobStartedAtRef.current = data.started_at;
    } catch (e: unknown) {
      const err = e as { response?: { status?: number; data?: { detail?: string } } };
      if (err?.response?.status === 409) {
        // Already running — adopt the in-flight job and keep polling it.
        try {
          const { data } = await api.get('/system/update/status');
          if (data && data.started_at != null) jobStartedAtRef.current = data.started_at;
        } catch { /* keep polling; status will catch up */ }
        return;
      }
      updateActiveRef.current = false;
      setUpdateJob({ state: 'failed', error: err?.response?.data?.detail || 'Failed to start update' });
    }
  };

  // Poll the self-update helper while a job is running. The backend/frontend
  // are recreated mid-flight, so transient fetch failures are expected and
  // ignored; polling resumes once the stack is back.
  useEffect(() => {
    if (updateJob?.state !== 'running') return;
    let active = true;
    const poll = () => {
      api.get('/system/update/status')
        .then(({ data }) => {
          if (!active) return;
          const s = data.state;
          // The updater only ever has one job, so any 'running' status is ours.
          // 'idle' means the job isn't registered yet (first poll racing the
          // POST) — ignore it so polling isn't torn down before it starts.
          if (s === 'idle') return;
          if (s === 'running') {
            setUpdateJob({ state: 'running', step: data.step, log: data.log || [] });
            return;
          }
          // Terminal (success/failed): only honour it for the job we started.
          // The updater keeps its previous job in memory, so a stale result
          // would otherwise reload the page before this update is applied.
          if (
            jobStartedAtRef.current != null &&
            data.started_at != null &&
            data.started_at === jobStartedAtRef.current
          ) {
            setUpdateJob({ state: s, step: data.step, log: data.log || [] });
          }
        })
        .catch(() => { /* stack likely restarting; keep polling */ });
    };
    poll();
    const iv = setInterval(poll, 2000);
    return () => { active = false; clearInterval(iv); };
  }, [updateJob?.state]);

  // A failed job releases the auto-reload lock so external upgrades reload
  // normally again and the admin can retry.
  useEffect(() => {
    if (updateJob?.state === 'failed') updateActiveRef.current = false;
  }, [updateJob?.state]);

  // On a successful update the stack is recreated; reload once the backend is
  // actually back and serving the fresh bundle. Waiting for /health avoids
  // reloading into a half-restarted stack (or before the update is applied).
  useEffect(() => {
    if (updateJob?.state !== 'success') return;
    let cancelled = false;
    const startedAt = Date.now();
    const reloadWhenReady = () => {
      if (cancelled) return;
      fetch('/health')
        .then(r => {
          if (cancelled) return;
          if (r.ok || Date.now() - startedAt > 60000) {
            window.location.reload();
          } else {
            setTimeout(reloadWhenReady, 1500);
          }
        })
        .catch(() => { if (!cancelled) setTimeout(reloadWhenReady, 1500); });
    };
    // Brief delay so the "Update applied — reloading…" line is visible first.
    const t = setTimeout(reloadWhenReady, 1500);
    return () => { cancelled = true; clearTimeout(t); };
  }, [updateJob?.state]);

  return (
    <div className="flex h-screen h-dvh overflow-hidden">
      {/* Mobile overlay */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 bg-black/50 z-40 lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-50 w-64 bg-slate-900 text-white flex flex-col transform transition-transform duration-200 ease-in-out lg:relative lg:translate-x-0 lg:transform-none ${
          sidebarOpen ? 'translate-x-0' : '-translate-x-full'
        } overflow-y-auto`}
      >
        <div className="p-6 border-b border-slate-700 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 shrink-0 bg-emerald-500 rounded-lg flex items-center justify-center">
              <Lock className="w-6 h-6 text-white" />
            </div>
            <div>
              <h1 className="text-lg font-bold">CertDax</h1>
              <p className="text-xs text-slate-400">SSL Dashboard</p>
            </div>
          </div>
          <button
            onClick={() => setSidebarOpen(false)}
            className="lg:hidden p-1 text-slate-400 hover:text-white transition-colors"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <nav className="flex-1 p-4 space-y-1">
          {navItems.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to === '/'}
              className={({ isActive }) =>
                `flex items-center gap-3 px-4 py-3 rounded-lg transition-colors ${
                  isActive
                    ? 'bg-emerald-600 text-white'
                    : 'text-slate-300 hover:bg-slate-800 hover:text-white'
                }`
              }
            >
              <item.icon className="w-5 h-5" />
              <span className="text-sm font-medium">{item.label}</span>
            </NavLink>
          ))}
          {currentUser?.is_admin && (
            <>
            <NavLink
              to="/reports"
              className={({ isActive }) =>
                `flex items-center gap-3 px-4 py-3 rounded-lg transition-colors ${
                  isActive
                    ? 'bg-emerald-600 text-white'
                    : 'text-slate-300 hover:bg-slate-800 hover:text-white'
                }`
              }
            >
              <FileText className="w-5 h-5" />
              <span className="text-sm font-medium">Reports</span>
            </NavLink>
            <NavLink
              to="/audit-log"
              className={({ isActive }) =>
                `flex items-center gap-3 px-4 py-3 rounded-lg transition-colors ${
                  isActive
                    ? 'bg-emerald-600 text-white'
                    : 'text-slate-300 hover:bg-slate-800 hover:text-white'
                }`
              }
            >
              <History className="w-5 h-5" />
              <span className="text-sm font-medium">Audit log</span>
            </NavLink>
            <NavLink
              to="/users"
              className={({ isActive }) =>
                `flex items-center gap-3 px-4 py-3 rounded-lg transition-colors ${
                  isActive
                    ? 'bg-emerald-600 text-white'
                    : 'text-slate-300 hover:bg-slate-800 hover:text-white'
                }`
              }
            >
              <Users className="w-5 h-5" />
              <span className="text-sm font-medium">Users</span>
            </NavLink>
            <NavLink
              to="/settings"
              className={({ isActive }) =>
                `flex items-center gap-3 px-4 py-3 rounded-lg transition-colors ${
                  isActive
                    ? 'bg-emerald-600 text-white'
                    : 'text-slate-300 hover:bg-slate-800 hover:text-white'
                }`
              }
            >
              <Settings className="w-5 h-5" />
              <span className="text-sm font-medium">Settings</span>
            </NavLink>
            </>
          )}
        </nav>

        <div className="px-4 pb-2">
          <div className="px-4 py-2 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <span
                className={`w-2 h-2 rounded-full shrink-0 transition-colors ${
                  serverOnline === null
                    ? 'bg-slate-500'
                    : serverOnline
                    ? 'bg-green-400'
                    : 'bg-red-400'
                }`}
              />
              <span className="text-xs text-slate-400">
                {serverOnline === null ? 'Connecting...' : serverOnline ? 'Server online' : 'Server offline'}
              </span>
            </div>
            {appVersion && (
              <span className="text-xs text-slate-500">v{appVersion}</span>
            )}
          </div>
          {updateInfo && (
            <>
            {updateInfo.security_patch_recommended && (
              <button
                type="button"
                onClick={() => setShowReleaseModal(true)}
                className="mb-1.5 w-full text-left flex items-start gap-2 px-4 py-2 rounded-lg bg-rose-500/10 hover:bg-rose-500/20 transition-colors"
                title="Security update recommended. Service remains operational, but patching soon is advised."
                aria-label="Security update recommended"
              >
                <AlertTriangle className="w-3.5 h-3.5 mt-0.5 text-rose-400 shrink-0" />
                <span className="text-xs text-rose-400 leading-tight">
                  <span className="font-semibold block">{updateInfo.security_notice || 'Security update recommended'}</span>
                  <span className="text-rose-300/90">Service remains operational. Please patch soon.</span>
                </span>
              </button>
            )}
            <button
              type="button"
              onClick={() => setShowReleaseModal(true)}
              className="w-full text-left flex items-center gap-2 px-4 py-1.5 rounded-lg bg-amber-500/10 hover:bg-amber-500/20 transition-colors"
            >
              <span className="w-2 h-2 rounded-full bg-amber-400 shrink-0" />
              <span className="text-xs text-amber-400 font-medium">v{updateInfo.latest} available</span>
            </button>
            </>
          )}
        </div>

        <div className="p-4 pb-[max(1rem,env(safe-area-inset-bottom))] border-t border-slate-700">
          <button
            onClick={handleLogout}
            className="flex items-center gap-3 px-4 py-3 rounded-lg text-slate-300 hover:bg-slate-800 hover:text-white transition-colors w-full"
          >
            <LogOut className="w-5 h-5" />
            <span className="text-sm font-medium">Log out</span>
          </button>
        </div>
      </aside>

      {/* Main content */}
      <div className="flex-1 flex flex-col overflow-hidden min-w-0">
        {/* Top header bar */}
        <header className="h-16 bg-white border-b border-slate-200 flex items-center justify-between px-4 sm:px-8 shrink-0">
          <button
            onClick={() => setSidebarOpen(true)}
            className="lg:hidden p-2 -ml-2 text-slate-500 hover:text-slate-700 transition-colors"
          >
            <Menu className="w-5 h-5" />
          </button>
          {currentUser && (
            <div className="flex items-center gap-2 ml-auto">
              <NotificationBell />
              <ThemeToggle />
              <div className="relative" ref={menuRef}>
              <button
                onClick={() => setShowProfileMenu(!showProfileMenu)}
                className="flex items-center gap-3 hover:bg-slate-50 rounded-lg px-3 py-2 transition-colors"
              >
                {currentUser.profile_image ? (
                  <img
                    src={currentUser.profile_image}
                    alt={currentUser.username}
                    className="w-8 h-8 rounded-full object-cover"
                  />
                ) : (
                  <div className="w-8 h-8 bg-emerald-500 rounded-full flex items-center justify-center">
                    <span className="text-sm font-semibold text-white">
                      {currentUser.username.charAt(0).toUpperCase()}
                    </span>
                  </div>
                )}
                <div className="text-left">
                  <p className="text-sm font-medium text-slate-900">{currentUser.display_name || currentUser.username}</p>
                  <p className="text-xs text-slate-400">
                    {currentUser.is_admin ? 'Administrator' : 'User'}
                    {currentUser.group_name ? ` · ${currentUser.group_name}` : ''}
                  </p>
                </div>
                <ChevronDown className="w-4 h-4 text-slate-400" />
              </button>

              {showProfileMenu && (
                <div className="absolute right-0 mt-2 w-48 bg-white rounded-lg shadow-lg border border-slate-200 py-1 z-50">
                  <Link
                    to="/profile"
                    onClick={() => setShowProfileMenu(false)}
                    className="flex items-center gap-2 px-4 py-2.5 text-sm text-slate-700 hover:bg-slate-50 transition-colors"
                  >
                    <Settings className="w-4 h-4" />
                    Profile settings
                  </Link>
                  <div className="border-t border-slate-100" />
                  <button
                    onClick={handleLogout}
                    className="flex items-center gap-2 px-4 py-2.5 text-sm text-red-600 hover:bg-red-50 transition-colors w-full"
                  >
                    <LogOut className="w-4 h-4" />
                    Log out
                  </button>
                </div>
              )}
            </div>
            </div>
          )}
        </header>

        <main className="flex-1 min-h-0 overflow-auto bg-slate-50">
          <div className="p-4 sm:p-6 lg:p-8">
            <Outlet />
          </div>
        </main>
      </div>

      {showReleaseModal && updateInfo && typeof document !== 'undefined' && createPortal(
        <div
          className="fixed inset-0 z-[100] bg-black/60 flex items-center justify-center p-4"
          onClick={() => { if (updateJob?.state !== 'running') setShowReleaseModal(false); }}
        >
          <div
            className="bg-slate-800 border border-slate-700 rounded-xl w-full max-w-2xl max-h-[85vh] flex flex-col shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-start justify-between p-5 border-b border-slate-700">
              <div>
                <h2 className="text-lg font-semibold text-slate-100">
                  {updateInfo.release_name || `CertDax v${updateInfo.latest}`}
                </h2>
                <p className="text-xs text-slate-400 mt-0.5">
                  Update from v{appVersion} to v{updateInfo.latest}
                </p>
              </div>
              <button
                onClick={() => { if (updateJob?.state !== 'running') setShowReleaseModal(false); }}
                className="text-slate-400 hover:text-slate-200 disabled:opacity-40"
                disabled={updateJob?.state === 'running'}
                aria-label="Close"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="p-5 overflow-y-auto">
              {updateInfo.security_patch_recommended && (
                <div className="mb-3 flex items-start gap-2 px-3 py-2 rounded-lg bg-rose-500/10 text-rose-300 text-xs">
                  <AlertTriangle className="w-4 h-4 mt-0.5 shrink-0" />
                  <span>{updateInfo.security_notice || 'Security patch recommended'}</span>
                </div>
              )}
              {updateInfo.release_notes ? (
                <pre className="whitespace-pre-wrap break-words text-sm text-slate-300 font-sans leading-relaxed m-0">
                  {updateInfo.release_notes}
                </pre>
              ) : (
                <p className="text-sm text-slate-400">No release notes provided for this version.</p>
              )}
            </div>

            {updateJob && (
              <div className="px-5 pb-1">
                <div className="rounded-lg bg-slate-900 border border-slate-700 p-3">
                  <div className="flex items-center gap-2 mb-1">
                    {updateJob.state === 'running' && (
                      <Loader2 className="w-3.5 h-3.5 text-amber-400 animate-spin shrink-0" />
                    )}
                    {updateJob.state === 'success' && (
                      <Loader2 className="w-3.5 h-3.5 text-emerald-400 animate-spin shrink-0" />
                    )}
                    <p className="text-xs font-medium text-slate-300">
                      {updateJob.state === 'running' && `Updating… (${updateJob.step || 'starting'})`}
                      {updateJob.state === 'success' && 'Update applied — reloading…'}
                      {updateJob.state === 'failed' && 'Update failed'}
                    </p>
                  </div>
                  {updateJob.state === 'running' && (
                    <p className="text-[11px] text-slate-500 mb-1">
                      This can take a minute. The dashboard may briefly go offline while the
                      backend restarts — this page will refresh automatically when it returns.
                    </p>
                  )}
                  {updateJob.error && <p className="text-xs text-rose-400">{updateJob.error}</p>}
                  {updateJob.log && updateJob.log.length > 0 && (
                    <pre className="mt-1 max-h-40 overflow-y-auto text-[11px] leading-snug text-slate-400 whitespace-pre-wrap break-words m-0">
                      {updateJob.log.slice(-40).join('\n')}
                    </pre>
                  )}
                </div>
              </div>
            )}

            <div className="flex items-center justify-between gap-3 p-5 border-t border-slate-700">
              <a
                href={updateInfo.release_url || '#'}
                target="_blank"
                rel="noopener noreferrer"
                className="text-xs text-slate-400 hover:text-slate-200 underline"
              >
                View full release
              </a>
              <div className="flex items-center gap-2">
                <button
                  onClick={() => setShowReleaseModal(false)}
                  disabled={updateJob?.state === 'running'}
                  className="px-3 py-1.5 rounded-lg text-xs text-slate-300 hover:bg-slate-700 disabled:opacity-50"
                >
                  Close
                </button>
                {updateInfo.self_update_available && updateJob?.state !== 'success' && (
                  <button
                    onClick={startUpdate}
                    disabled={updateJob?.state === 'running'}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium bg-amber-500/90 hover:bg-amber-500 text-slate-900 disabled:opacity-50"
                  >
                    {updateJob?.state === 'running' && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                    {updateJob?.state === 'running' ? 'Updating…' : 'Update now'}
                  </button>
                )}
              </div>
            </div>
          </div>
        </div>,
        document.body
      )}
    </div>
  );
}
