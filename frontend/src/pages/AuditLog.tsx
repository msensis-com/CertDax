import { useEffect, useState, Fragment } from 'react';
import { History, RefreshCw, AlertCircle, ChevronLeft, ChevronRight, Filter, Calendar, X, Eye, Download, ArrowLeft } from 'lucide-react';
import api from '../services/api';
import OpenBaoActivity from './OpenBaoActivity';
import AuditUnlockGate from '../components/AuditUnlockGate';

interface AuditLogEntry {
  id: number;
  timestamp: string;
  user_id: number | null;
  username: string | null;
  group_id: number | null;
  action: string;
  resource_type: string | null;
  resource_id: number | null;
  resource_name: string | null;
  ip_address: string | null;
  user_agent: string | null;
  success: boolean;
  details: string | null;
}

interface AuditLogList {
  total: number;
  items: AuditLogEntry[];
}

const PAGE_SIZE = 50;

const RESOURCE_LABELS: Record<string, string> = {
  app_settings: 'Application settings',
  smtp_settings: 'SMTP settings',
  oidc_settings: 'OIDC settings',
  certificate: 'Certificate',
  certificates: 'Certificate',
  selfsigned: 'Self-signed certificate',
  self_signed: 'Self-signed certificate',
  self_signed_certificate: 'Self-signed certificate',
  ca: 'Certificate authority',
  certificate_authority: 'Certificate authority',
  user: 'User',
  users: 'User',
  group: 'Group',
  groups: 'Group',
  agent: 'Agent',
  agents: 'Agent',
  agent_group: 'Agent group',
  deployment: 'Deployment',
  deployment_target: 'Deployment target',
  api_key: 'API key',
  provider: 'DNS provider',
  k8s_operator: 'Kubernetes operator',
  k8s_deployment: 'Kubernetes deployment',
  email_template: 'Email template',
  notification: 'Notification',
  monthly_report: 'Monthly report',
  auth_method: 'Login method',
};

// Resource types where there is only one row, so the numeric id is noise.
const SINGLETON_RESOURCES = new Set([
  'app_settings',
  'smtp_settings',
  'oidc_settings',
  'auth_method',
]);

function humanResourceLabel(rtype: string): string {
  if (RESOURCE_LABELS[rtype]) return RESOURCE_LABELS[rtype];
  if (!rtype) return '';
  const spaced = rtype.replace(/_/g, ' ');
  return spaced.charAt(0).toUpperCase() + spaced.slice(1);
}

function shortAction(a: string): string {
  return a;
}

// IANA timezones that conventionally use 12-hour clock notation. Anything
// else renders as 24h. Mirrors the backend report_service map.
const HOUR12_ZONES = new Set<string>([
  'Europe/London', 'Europe/Dublin',
  'Asia/Seoul', 'Asia/Hong_Kong', 'Asia/Taipei',
  'Asia/Singapore', 'Asia/Kolkata', 'Asia/Calcutta',
  'Asia/Dubai', 'Asia/Riyadh', 'Asia/Kuala_Lumpur',
  'Australia/Sydney', 'Australia/Melbourne', 'Australia/Perth',
  'Australia/Brisbane', 'Pacific/Auckland',
  'America/Mexico_City', 'America/Bogota',
  'Africa/Cairo', 'Africa/Lagos',
]);

function usesHour12(tz: string): boolean {
  if (HOUR12_ZONES.has(tz)) return true;
  if (tz.startsWith('America/')) return true;
  return false;
}

// Returns the [from, to] UTC ISO instants that bracket the given local
// calendar day in the given IANA timezone, so the API filter matches what
// the user sees in the When column.
function zonedDayBounds(dateStr: string, tz: string): { from: string; to: string } | null {
  if (!dateStr) return null;
  const [y, m, d] = dateStr.split('-').map(Number);
  if (!y || !m || !d) return null;
  return zonedRangeBounds(y, m, d, y, m, d, tz);
}

// Returns the [from, to] UTC ISO instants for a whole calendar month in tz.
function zonedMonthBounds(monthStr: string, tz: string): { from: string; to: string } | null {
  if (!monthStr) return null;
  const [y, m] = monthStr.split('-').map(Number);
  if (!y || !m) return null;
  // Last day of month: day 0 of next month.
  const lastDay = new Date(Date.UTC(y, m, 0)).getUTCDate();
  return zonedRangeBounds(y, m, 1, y, m, lastDay, tz);
}

// Convert a local Y-M-D wall-clock in `tz` to its UTC instant.
function wallClockInZoneToUTC(
  y: number, m: number, d: number, h: number, mi: number, s: number, tz: string,
): number {
  const guess = Date.UTC(y, m - 1, d, h, mi, s);
  try {
    const parts = new Intl.DateTimeFormat('en-US', {
      timeZone: tz || 'UTC',
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
      hourCycle: 'h23',
    }).formatToParts(new Date(guess));
    const get = (t: string) => Number(parts.find((p) => p.type === t)?.value);
    const asUTC = Date.UTC(get('year'), get('month') - 1, get('day'), get('hour'), get('minute'), get('second'));
    const offset = asUTC - guess;
    return guess - offset;
  } catch {
    return guess;
  }
}

function zonedRangeBounds(
  y1: number, m1: number, d1: number,
  y2: number, m2: number, d2: number,
  tz: string,
): { from: string; to: string } {
  const fromMs = wallClockInZoneToUTC(y1, m1, d1, 0, 0, 0, tz);
  const toMs = wallClockInZoneToUTC(y2, m2, d2, 23, 59, 59, tz) + 999;
  return { from: new Date(fromMs).toISOString(), to: new Date(toMs).toISOString() };
}

function formatTimestamp(ts: string, tz: string): string {
  const hour12 = usesHour12(tz);
  const fmt = new Intl.DateTimeFormat(hour12 ? 'en-GB' : 'en-GB', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12,
    timeZone: tz || undefined,
  });
  return fmt.format(new Date(ts));
}

function todayLocalISODate(): string {
  const d = new Date();
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${y}-${m}-${day}`;
}

const MONTH_NAMES = [
  'January', 'February', 'March', 'April', 'May', 'June',
  'July', 'August', 'September', 'October', 'November', 'December',
];

export default function AuditLog() {
  return (
    <AuditUnlockGate>
      <AuditLogInner />
    </AuditUnlockGate>
  );
}

function AuditLogInner() {
  const [data, setData] = useState<AuditLogList>({ total: 0, items: [] });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [offset, setOffset] = useState(0);
  const [actionFilter, setActionFilter] = useState('');
  const [successFilter, setSuccessFilter] = useState<'' | 'true' | 'false'>('');
  const [monthFilter, setMonthFilter] = useState<number | ''>('');
  const [yearFilter, setYearFilter] = useState<number | ''>('');
  const [userFilter, setUserFilter] = useState<string>('');
  const [users, setUsers] = useState<{ id: number; username: string }[]>([]);
  const [expanded, setExpanded] = useState<number | null>(null);
  const [appTz, setAppTz] = useState<string>('UTC');
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [exporting, setExporting] = useState(false);
  const [periods, setPeriods] = useState<{ year: number; month: number }[]>([]);
  // Bumping this token forces a refetch with the latest filter state, even
  // when offset is already 0. Avoids stale-closure bugs where calling load()
  // directly from an event handler still sees the previous filter values.
  const [reloadToken, setReloadToken] = useState(0);
  // Top-level tab. The OpenBao tab renders the dedicated activity
  // dashboard component; everything else here pertains to the
  // CertDax application audit log.
  const [tab, setTab] = useState<'certdax' | 'openbao'>('certdax');

  // Months/years available given the other selection. When neither is
  // selected we offer all distinct values; when one is set we narrow the
  // other to combinations that actually exist in the data.
  const availableYears: number[] = (() => {
    const ys = periods
      .filter((p) => monthFilter === '' || p.month === monthFilter)
      .map((p) => p.year);
    return Array.from(new Set(ys)).sort((a, b) => b - a);
  })();
  const availableMonths: number[] = (() => {
    const ms = periods
      .filter((p) => yearFilter === '' || p.year === yearFilter)
      .map((p) => p.month);
    return Array.from(new Set(ms)).sort((a, b) => a - b);
  })();

  // Returns the active date bounds: a specific month+year if both are
  // selected, otherwise today.
  const computeDateBounds = (): { from: string; to: string } | null => {
    if (monthFilter !== '' && yearFilter !== '') {
      const mm = String(monthFilter).padStart(2, '0');
      return zonedMonthBounds(`${yearFilter}-${mm}`, appTz);
    }
    return zonedDayBounds(todayLocalISODate(), appTz);
  };

  const buildExportParams = (): Record<string, string> => {
    const params: Record<string, string> = {};
    if (actionFilter) params.action = actionFilter;
    if (successFilter !== '') params.success = successFilter;
    if (userFilter) params.user_id = userFilter;
    const bounds = computeDateBounds();
    if (bounds) {
      params.from = bounds.from;
      params.to = bounds.to;
    }
    return params;
  };

  const fetchExportBlob = async (): Promise<Blob> => {
    // PDF generation can take much longer than the 10s default axios
    // timeout when the audit log has many rows. A short timeout would
    // surface as NS_BINDING_ABORTED in the browser and leave the user
    // with a generic "Could not generate audit log preview" error.
    const res = await api.get('/audit-logs/export.pdf', {
      params: buildExportParams(),
      responseType: 'blob',
      timeout: 300_000,
    });
    return res.data as Blob;
  };

  const handlePreview = async () => {
    setError('');
    setExporting(true);
    try {
      const blob = await fetchExportBlob();
      const url = window.URL.createObjectURL(blob);
      // Revoke any previous URL to avoid leaks.
      if (previewUrl) window.URL.revokeObjectURL(previewUrl);
      setPreviewUrl(url);
    } catch {
      setError('Could not generate audit log preview.');
    } finally {
      setExporting(false);
    }
  };

  const handleExport = async () => {
    setError('');
    setExporting(true);
    try {
      const blob = await fetchExportBlob();
      const url = window.URL.createObjectURL(blob);
      const stamp = new Date().toISOString().replace(/[:T]/g, '-').slice(0, 19);
      const a = document.createElement('a');
      a.href = url;
      a.download = `certdax-audit-log-${stamp}.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => window.URL.revokeObjectURL(url), 60_000);
    } catch {
      setError('Could not export audit log.');
    } finally {
      setExporting(false);
    }
  };

  const closePreview = () => {
    if (previewUrl) window.URL.revokeObjectURL(previewUrl);
    setPreviewUrl(null);
  };

  useEffect(() => {
    return () => {
      if (previewUrl) window.URL.revokeObjectURL(previewUrl);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const load = async () => {
    setLoading(true);
    setError('');
    try {
      const params: Record<string, string | number> = {
        limit: PAGE_SIZE,
        offset,
      };
      if (actionFilter) params.action = actionFilter;
      if (successFilter !== '') params.success = successFilter;
      if (userFilter) params.user_id = userFilter;
      const bounds = computeDateBounds();
      if (bounds) {
        params.from = bounds.from;
        params.to = bounds.to;
      }
      const { data } = await api.get<AuditLogList>('/audit-logs', { params });
      setData(data);
    } catch {
      setError('Could not load audit log.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [offset, reloadToken]);

  useEffect(() => {
    api
      .get('/settings/app')
      .then(({ data }) => {
        if (data?.timezone) setAppTz(data.timezone);
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    api
      .get<{ id: number; username: string }[]>('/users')
      .then(({ data }) => {
        setUsers(
          [...data].sort((a, b) => a.username.localeCompare(b.username)),
        );
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    api
      .get<{ year: number; month: number }[]>('/audit-logs/periods')
      .then(({ data }) => setPeriods(data))
      .catch(() => {});
  }, []);

  const applyFilters = () => {
    setOffset(0);
    setReloadToken((t) => t + 1);
  };

  const total = data.total;
  const page = Math.floor(offset / PAGE_SIZE) + 1;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  const previewBlock = previewUrl ? (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0">
          <h2 className="text-xl font-bold text-slate-900 flex items-center gap-2">
            <History className="w-6 h-6 text-emerald-500 shrink-0" />
            Audit log preview
          </h2>
          <p className="text-sm text-slate-500 mt-1">
            PDF of the current filtered view. Use Export to save it.
          </p>
        </div>
        <div className="flex items-center gap-2 shrink-0">
          <button
            type="button"
            onClick={handleExport}
            disabled={exporting}
            className="flex items-center gap-2 bg-slate-700 hover:bg-slate-800 disabled:opacity-60 text-white px-4 py-2 rounded-lg text-sm font-medium transition-colors whitespace-nowrap"
          >
            <Download className="w-4 h-4" />
            Export PDF
          </button>
          <button
            type="button"
            onClick={closePreview}
            className="flex items-center gap-2 bg-white border border-slate-300 hover:bg-slate-50 text-slate-700 px-4 py-2 rounded-lg text-sm font-medium transition-colors whitespace-nowrap"
          >
            <ArrowLeft className="w-4 h-4" />
            Back
          </button>
        </div>
      </div>
      <div className="bg-white rounded-xl shadow-sm border border-slate-200 overflow-hidden">
        <iframe
          src={previewUrl}
          title="Audit log preview"
          className="w-full"
          style={{ height: 'calc(100vh - 220px)', minHeight: '600px', border: 0 }}
        />
      </div>
    </div>
  ) : null;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900 flex items-center gap-2">
          <History className="w-6 h-6 text-emerald-500" />
          Audit log
        </h1>
        <p className="text-sm text-slate-500 mt-1">
          Chronological record of authentication, settings, user and report
          activity. Use Preview or Export PDF to save the current filtered view.
        </p>
      </div>

      {/* Tab switcher: CertDax application events vs. OpenBao secret-store events. */}
      <div className="border-b border-slate-200 flex gap-6 -mt-2">
        <button
          onClick={() => setTab('certdax')}
          className={`pb-2 -mb-px text-sm font-medium transition border-b-2 ${
            tab === 'certdax'
              ? 'border-emerald-500 text-slate-900'
              : 'border-transparent text-slate-500 hover:text-slate-800'
          }`}
        >
          CertDax actions
        </button>
        <button
          onClick={() => setTab('openbao')}
          className={`pb-2 -mb-px text-sm font-medium transition border-b-2 ${
            tab === 'openbao'
              ? 'border-emerald-500 text-slate-900'
              : 'border-transparent text-slate-500 hover:text-slate-800'
          }`}
        >
          OpenBao activity
        </button>
      </div>

      {tab === 'openbao' ? (
        <OpenBaoActivity />
      ) : previewBlock ? (
        previewBlock
      ) : (
        <>
          {error && (
        <div className="flex items-start gap-2 bg-red-50 border border-red-200 text-red-800 px-4 py-3 rounded-lg text-sm">
          <AlertCircle className="w-5 h-5 shrink-0 mt-0.5" />
          <span>{error}</span>
        </div>
      )}

      <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-4">
        <div className="flex flex-wrap items-end gap-3">
          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">Action</label>
            <input
              type="text"
              placeholder="e.g. auth.login"
              value={actionFilter}
              onChange={(e) => setActionFilter(e.target.value)}
              className="border border-slate-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">Status</label>
            <select
              value={successFilter}
              onChange={(e) => setSuccessFilter(e.target.value as '' | 'true' | 'false')}
              className="border border-slate-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500"
            >
              <option value="">Any</option>
              <option value="true">Success</option>
              <option value="false">Failure</option>
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">User</label>
            <select
              value={userFilter}
              onChange={(e) => setUserFilter(e.target.value)}
              className="border border-slate-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500"
            >
              <option value="">Any</option>
              {users.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.username}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1 flex items-center gap-1">
              <Calendar className="w-3 h-3" />
              Month
            </label>
            <select
              value={monthFilter}
              onChange={(e) => setMonthFilter(e.target.value === '' ? '' : parseInt(e.target.value))}
              disabled={availableMonths.length === 0}
              className="border border-slate-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500 disabled:bg-slate-50 disabled:text-slate-400"
            >
              <option value="">Today</option>
              {availableMonths.map((m) => (
                <option key={m} value={m}>
                  {MONTH_NAMES[m - 1]}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">Year</label>
            <select
              value={yearFilter}
              onChange={(e) => setYearFilter(e.target.value === '' ? '' : parseInt(e.target.value))}
              disabled={availableYears.length === 0}
              className="border border-slate-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500 disabled:bg-slate-50 disabled:text-slate-400"
            >
              <option value="">Today</option>
              {availableYears.map((y) => (
                <option key={y} value={y}>
                  {y}
                </option>
              ))}
            </select>
          </div>
          <button
            type="button"
            onClick={applyFilters}
            className="flex items-center gap-2 bg-emerald-500 hover:bg-emerald-600 text-white px-4 py-2 rounded-lg text-sm font-medium transition-colors"
          >
            <Filter className="w-4 h-4" />
            Apply Filters
          </button>
          <button
            type="button"
            onClick={() => {
              setActionFilter('');
              setSuccessFilter('');
              setMonthFilter('');
              setYearFilter('');
              setUserFilter('');
              setOffset(0);
              setReloadToken((t) => t + 1);
            }}
            className="flex items-center gap-2 bg-red-500 hover:bg-red-600 text-white px-4 py-2 rounded-lg text-sm font-medium transition-colors"
            title="Reset all filters"
          >
            <X className="w-4 h-4" />
            Clear Filters
          </button>
          <button
            type="button"
            onClick={handlePreview}
            disabled={exporting}
            className="flex items-center gap-2 bg-white border border-slate-300 hover:bg-slate-50 disabled:opacity-60 text-slate-700 px-4 py-2 rounded-lg text-sm font-medium transition-colors"
            title="Preview a PDF of the current view"
          >
            <Eye className="w-4 h-4" />
            Preview PDF
          </button>
          <button
            type="button"
            onClick={handleExport}
            disabled={exporting}
            className="flex items-center gap-2 bg-slate-700 hover:bg-slate-800 disabled:opacity-60 text-white px-4 py-2 rounded-lg text-sm font-medium transition-colors"
            title="Download a PDF of the current view"
          >
            <Download className="w-4 h-4" />
            Export PDF
          </button>
          <button
            type="button"
            onClick={load}
            className="ml-auto text-xs text-slate-500 hover:text-slate-700 flex items-center gap-1"
          >
            <RefreshCw className="w-3 h-3" />
            Refresh
          </button>
        </div>
      </div>

      <div className="bg-white rounded-xl shadow-sm border border-slate-200">
        {loading ? (
          <div className="p-6 text-sm text-slate-500">Loading...</div>
        ) : data.items.length === 0 ? (
          <div className="p-6 text-sm text-slate-500">No entries match the current filters.</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-[900px] w-full text-sm">
              <thead className="text-xs uppercase text-slate-500 bg-slate-50">
                <tr>
                  <th className="px-4 py-3 text-left">When</th>
                  <th className="px-4 py-3 text-left">User</th>
                  <th className="px-4 py-3 text-left">Action</th>
                  <th className="px-4 py-3 text-left">Resource</th>
                  <th className="px-4 py-3 text-left">IP</th>
                  <th className="px-4 py-3 text-center">OK</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {data.items.map((e) => (
                  <Fragment key={e.id}>
                    <tr
                      className="hover:bg-slate-50 cursor-pointer"
                      onClick={() => setExpanded(expanded === e.id ? null : e.id)}
                    >
                      <td className="px-4 py-2 text-slate-600 whitespace-nowrap">
                        {formatTimestamp(e.timestamp, appTz)}
                      </td>
                      <td className="px-4 py-2 text-slate-700">{e.username || '—'}</td>
                      <td className="px-4 py-2 font-medium text-slate-900">{shortAction(e.action)}</td>
                      <td className="px-4 py-2 text-slate-600 whitespace-nowrap">
                        {e.resource_type || e.resource_name || e.resource_id !== null ? (
                          <span>
                            {e.resource_type && (
                              <span className="text-slate-700">
                                {humanResourceLabel(e.resource_type)}
                              </span>
                            )}
                            {e.resource_name ? (
                              <span className="text-slate-500"> · {e.resource_name}</span>
                            ) : e.resource_id !== null && !SINGLETON_RESOURCES.has(e.resource_type || '') ? (
                              <span className="text-slate-400"> #{e.resource_id}</span>
                            ) : null}
                          </span>
                        ) : (
                          '—'
                        )}
                      </td>
                      <td className="px-4 py-2 text-slate-500 text-xs">{e.ip_address || '—'}</td>
                      <td className="px-4 py-2 text-center">
                        {e.success ? (
                          <span className="inline-block w-2 h-2 rounded-full bg-emerald-500" title="Success" />
                        ) : (
                          <span className="inline-block w-2 h-2 rounded-full bg-red-500" title="Failure" />
                        )}
                      </td>
                    </tr>
                    {expanded === e.id && (
                      <tr className="bg-slate-50">
                        <td colSpan={6} className="px-4 py-3 text-xs text-slate-600">
                          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                            <div>
                              <div className="font-medium text-slate-700 mb-1">User agent</div>
                              <div className="break-all">{e.user_agent || '—'}</div>
                            </div>
                            <div>
                              <div className="font-medium text-slate-700 mb-1">Details</div>
                              <pre className="whitespace-pre-wrap break-all text-[11px] text-slate-700 bg-white border border-slate-200 rounded p-2">
                                {e.details || '—'}
                              </pre>
                            </div>
                          </div>
                        </td>
                      </tr>
                    )}
                  </Fragment>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <div className="flex items-center justify-between px-4 py-3 border-t border-slate-200 text-xs text-slate-500">
          <span>
            {total === 0
              ? 'No entries'
              : `Showing ${offset + 1}–${Math.min(offset + data.items.length, total)} of ${total}`}
          </span>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
              disabled={offset === 0}
              className="flex items-center gap-1 px-2 py-1 rounded hover:bg-slate-100 disabled:opacity-40 disabled:hover:bg-transparent"
            >
              <ChevronLeft className="w-3.5 h-3.5" />
              Prev
            </button>
            <span>
              Page {page} / {totalPages}
            </span>
            <button
              type="button"
              onClick={() => setOffset(offset + PAGE_SIZE)}
              disabled={offset + PAGE_SIZE >= total}
              className="flex items-center gap-1 px-2 py-1 rounded hover:bg-slate-100 disabled:opacity-40 disabled:hover:bg-transparent"
            >
              Next
              <ChevronRight className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      </div>
        </>
      )}
    </div>
  );
}
