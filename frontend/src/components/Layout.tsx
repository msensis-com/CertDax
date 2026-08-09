import { Outlet, NavLink, useNavigate, useLocation, Link } from 'react-router-dom';
import { useEffect, useState, useRef } from 'react';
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
    security_patch_recommended?: boolean;
    security_notice?: string;
  } | null>(null);
  const [serverOnline, setServerOnline] = useState<boolean | null>(null);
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
                    window.location.reload();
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

  return (
    <div className="flex h-screen overflow-hidden">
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
              <a
                href={updateInfo.release_url || '#'}
                target="_blank"
                rel="noopener noreferrer"
                className="mb-1.5 flex items-start gap-2 px-4 py-2 rounded-lg bg-rose-500/10 hover:bg-rose-500/20 transition-colors"
                title="Security update recommended. Service remains operational, but patching soon is advised."
                aria-label="Security update recommended"
              >
                <AlertTriangle className="w-3.5 h-3.5 mt-0.5 text-rose-400 shrink-0" />
                <span className="text-xs text-rose-400 leading-tight">
                  <span className="font-semibold block">{updateInfo.security_notice || 'Security update recommended'}</span>
                  <span className="text-rose-300/90">Service remains operational. Please patch soon.</span>
                </span>
              </a>
            )}
            <a
              href={updateInfo.release_url || '#'}
              target="_blank"
              rel="noopener noreferrer"
              className="flex items-center gap-2 px-4 py-1.5 rounded-lg bg-amber-500/10 hover:bg-amber-500/20 transition-colors"
            >
              <span className="w-2 h-2 rounded-full bg-amber-400 shrink-0" />
              <span className="text-xs text-amber-400 font-medium">v{updateInfo.latest} available</span>
            </a>
            </>
          )}
        </div>

        <div className="p-4 border-t border-slate-700">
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
    </div>
  );
}
