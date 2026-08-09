import { useEffect, useState } from 'react';
import { RefreshCw, AlertCircle, Eye, X, Filter, Download, ArrowLeft, History } from 'lucide-react';
import api from '../services/api';

// Mirrors backend app/models/openbao_event.py CATEGORIES tuple.
// Kept in code for the chip ordering and labels; the canonical list
// lives server-side and unknown values are still rendered (just
// without a custom colour).
interface CategoryMeta {
  key: string;
  label: string;
  // Tailwind classes for the chip background / text. We deliberately
  // pick muted shades so a busy operator's eye is drawn to red
  // (failures) rather than a wall of brightly coloured chips.
  cls: string;
}

const CATEGORY_META: CategoryMeta[] = [
  { key: 'pki_issue', label: 'PKI issue', cls: 'bg-emerald-50 text-emerald-600' },
  { key: 'pki_revoke', label: 'PKI revoke', cls: 'bg-amber-50 text-amber-600' },
  { key: 'pki_crl', label: 'PKI CRL', cls: 'bg-amber-50 text-amber-600' },
  { key: 'auth_login', label: 'Auth login', cls: 'bg-blue-50 text-blue-600' },
  { key: 'auth_failure', label: 'Auth failure', cls: 'bg-red-50 text-red-600' },
  { key: 'kv', label: 'KV', cls: 'bg-violet-50 text-violet-600' },
  { key: 'seal', label: 'Seal', cls: 'bg-slate-100 text-slate-700' },
  { key: 'policy', label: 'Policy', cls: 'bg-indigo-50 text-indigo-600' },
  { key: 'other', label: 'Other', cls: 'bg-slate-50 text-slate-600' },
];

interface OpenBaoEvent {
  id: number;
  timestamp: string | null;
  category: string;
  operation: string | null;
  path: string | null;
  actor: string | null;
  remote_addr: string | null;
  request_id: string | null;
  success: boolean;
  summary: string | null;
  error: string | null;
}

interface ListResponse {
  total: number;
  items: OpenBaoEvent[];
}

interface SummaryResponse {
  since: string;
  hours: number;
  counters: Record<string, { total: number; failed: number }>;
}

const PAGE_SIZE = 50;

// The OpenBao activity view is scoped to a rolling window (matching the
// "Last 24h" heading and the summary chip counters). Both the list and
// the PDF export are bounded by this so the table can never show events
// older than the window even though the backend retains ~30 days.
const WINDOW_HOURS = 24;

// UTC ISO instant marking the start of the rolling window. Computed at
// call time so it always tracks "now minus WINDOW_HOURS".
function windowFromIso(): string {
  return new Date(Date.now() - WINDOW_HOURS * 60 * 60 * 1000).toISOString();
}

function categoryClass(cat: string): string {
  return CATEGORY_META.find((c) => c.key === cat)?.cls ?? 'bg-slate-100 text-slate-700';
}

function categoryLabel(cat: string): string {
  return CATEGORY_META.find((c) => c.key === cat)?.label ?? cat;
}

function formatTs(ts: string | null): string {
  if (!ts) return '—';
  try {
    return new Date(ts).toLocaleString();
  } catch {
    return ts;
  }
}

export default function OpenBaoActivity() {
  const [items, setItems] = useState<OpenBaoEvent[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [category, setCategory] = useState<string>('');
  const [search, setSearch] = useState('');
  const [searchInput, setSearchInput] = useState('');
  const [successFilter, setSuccessFilter] = useState<'' | 'true' | 'false'>('');
  const [summary, setSummary] = useState<SummaryResponse | null>(null);
  const [selected, setSelected] = useState<OpenBaoEvent | null>(null);
  const [exporting, setExporting] = useState(false);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);

  const buildExportParams = (): Record<string, string> => {
    const params: Record<string, string> = {};
    // Scope the export to the same rolling window as the on-screen list.
    params.from = windowFromIso();
    if (category) params.category = category;
    if (search) params.search = search;
    if (successFilter) params.success = successFilter;
    return params;
  };

  const fetchExportBlob = async (): Promise<Blob> => {
    // PDF generation can take longer than the default 10s axios
    // timeout when the audit log spans many days; mirror the audit
    // log export and bump it to 5 minutes.
    const res = await api.get('/openbao-events/export.pdf', {
      params: buildExportParams(),
      responseType: 'blob',
      timeout: 300_000,
    });
    return res.data as Blob;
  };

  const handlePreview = async () => {
    setError(null);
    setExporting(true);
    try {
      const blob = await fetchExportBlob();
      const url = window.URL.createObjectURL(blob);
      if (previewUrl) window.URL.revokeObjectURL(previewUrl);
      setPreviewUrl(url);
    } catch {
      setError('Could not generate OpenBao activity preview.');
    } finally {
      setExporting(false);
    }
  };

  const handleExport = async () => {
    setError(null);
    setExporting(true);
    try {
      const blob = await fetchExportBlob();
      const url = window.URL.createObjectURL(blob);
      const stamp = new Date().toISOString().replace(/[:T]/g, '-').slice(0, 19);
      const a = document.createElement('a');
      a.href = url;
      a.download = `certdax-openbao-activity-${stamp}.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => window.URL.revokeObjectURL(url), 60_000);
    } catch {
      setError('Could not export OpenBao activity.');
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

  async function load() {
    setLoading(true);
    setError(null);
    try {
      const params: Record<string, string | number> = {
        limit: PAGE_SIZE,
        offset: page * PAGE_SIZE,
        // Only show events within the rolling window so the table
        // matches the "Last 24h" heading and summary chips.
        from: windowFromIso(),
      };
      if (category) params.category = category;
      if (search) params.search = search;
      if (successFilter) params.success = successFilter;
      const [list, summ] = await Promise.all([
        api.get<ListResponse>('/openbao-events', { params }),
        api.get<SummaryResponse>('/openbao-events/summary', { params: { hours: WINDOW_HOURS } }),
      ]);
      setItems(list.data.items);
      setTotal(list.data.total);
      setSummary(summ.data);
    } catch (e: unknown) {
      const msg = e instanceof Error ? e.message : 'Failed to load OpenBao events';
      setError(msg);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [page, category, successFilter, search]);

  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  if (previewUrl) {
    return (
      <div className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="min-w-0">
            <h2 className="text-xl font-bold text-slate-900 flex items-center gap-2">
              <History className="w-6 h-6 text-emerald-500 shrink-0" />
              OpenBao activity preview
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
            title="OpenBao activity preview"
            className="w-full"
            style={{ height: 'calc(100vh - 220px)', minHeight: '600px', border: 0 }}
          />
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {error && (
        <div className="flex items-start gap-2 bg-red-50 border border-red-200 text-red-800 px-4 py-3 rounded-lg text-sm">
          <AlertCircle className="w-5 h-5 shrink-0 mt-0.5" />
          <span>{error}</span>
        </div>
      )}

      {/* 24h summary chips */}
      <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-4">
        <div className="flex items-center justify-between mb-3">
          <h2 className="text-sm font-semibold text-slate-700">Last 24h</h2>
          <span className="text-xs text-slate-400">
            Source: OpenBao file audit device · {summary ? `since ${formatTs(summary.since)}` : '…'}
          </span>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => { setCategory(''); setPage(0); }}
            className={`px-3 py-1.5 rounded-full text-xs font-medium transition ${
              category === '' ? 'bg-slate-900 text-white' : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
            }`}
          >
            All
          </button>
          {CATEGORY_META.map((c) => {
            const counts = summary?.counters?.[c.key] ?? { total: 0, failed: 0 };
            const active = category === c.key;
            return (
              <button
                key={c.key}
                type="button"
                onClick={() => { setCategory(active ? '' : c.key); setPage(0); }}
                className={`px-3 py-1.5 rounded-full text-xs font-medium transition flex items-center gap-1.5 ${
                  active ? 'ring-2 ring-offset-1 ring-slate-900' : ''
                } ${c.cls} hover:opacity-90`}
                title={`${c.label}: ${counts.total} events, ${counts.failed} failed`}
              >
                <span>{c.label}</span>
                <span className="font-mono">{counts.total}</span>
                {counts.failed > 0 && (
                  <span className="ml-1 px-1.5 rounded bg-red-600/90 text-white">
                    {counts.failed}
                  </span>
                )}
              </button>
            );
          })}
        </div>
      </div>

      {/* Filters */}
      <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-4">
        <div className="flex flex-wrap items-end gap-3">
          <div className="flex-1 min-w-[240px]">
            <label className="block text-xs font-medium text-slate-600 mb-1">Search</label>
            <input
              type="text"
              placeholder="path, summary or actor"
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter') {
                  setSearch(searchInput);
                  setPage(0);
                }
              }}
              className="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">Status</label>
            <select
              value={successFilter}
              onChange={(e) => { setSuccessFilter(e.target.value as '' | 'true' | 'false'); setPage(0); }}
              className="border border-slate-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500"
            >
              <option value="">All</option>
              <option value="true">Success</option>
              <option value="false">Failed</option>
            </select>
          </div>
          <button
            onClick={() => { setSearch(searchInput); setPage(0); }}
            className="inline-flex items-center gap-2 px-3 py-2 rounded-lg bg-slate-900 text-white text-sm hover:bg-slate-800"
          >
            <Filter className="w-4 h-4" />
            Apply
          </button>
          <button
            onClick={() => void load()}
            className="inline-flex items-center gap-2 px-3 py-2 rounded-lg border border-slate-300 text-sm text-slate-700 hover:bg-slate-50"
          >
            <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
            Refresh
          </button>
          <button
            type="button"
            onClick={handlePreview}
            disabled={exporting}
            className="inline-flex items-center gap-2 px-3 py-2 rounded-lg bg-white border border-slate-300 hover:bg-slate-50 disabled:opacity-60 text-slate-700 text-sm font-medium transition-colors"
            title="Preview a PDF of the current view"
          >
            <Eye className="w-4 h-4" />
            Preview PDF
          </button>
          <button
            type="button"
            onClick={handleExport}
            disabled={exporting}
            className="inline-flex items-center gap-2 px-3 py-2 rounded-lg bg-slate-700 hover:bg-slate-800 disabled:opacity-60 text-white text-sm font-medium transition-colors"
            title="Download a PDF of the current view"
          >
            <Download className="w-4 h-4" />
            Export PDF
          </button>
        </div>
      </div>

      {/* Table */}
      <div className="bg-white rounded-xl shadow-sm border border-slate-200 overflow-hidden">
        <div className="overflow-x-auto">
          <table className="min-w-[900px] w-full text-sm">
            <thead className="bg-slate-50 text-slate-600 text-xs uppercase tracking-wide">
              <tr>
                <th className="px-4 py-2 text-left">Time</th>
                <th className="px-4 py-2 text-left">Category</th>
                <th className="px-4 py-2 text-left">Op</th>
                <th className="px-4 py-2 text-left">Path</th>
                <th className="px-4 py-2 text-left">Summary</th>
                <th className="px-4 py-2 text-left">Actor</th>
                <th className="px-4 py-2 text-left">Source</th>
                <th className="px-4 py-2"></th>
              </tr>
            </thead>
            <tbody>
              {items.length === 0 && !loading && (
                <tr>
                  <td colSpan={8} className="px-4 py-8 text-center text-slate-500">
                    No OpenBao events match the current filters.
                  </td>
                </tr>
              )}
              {items.map((ev) => (
                <tr
                  key={ev.id}
                  className={`border-t border-slate-100 hover:bg-slate-50 ${
                    !ev.success ? 'bg-red-50/40' : ''
                  }`}
                >
                  <td className="px-4 py-2 whitespace-nowrap text-slate-700">{formatTs(ev.timestamp)}</td>
                  <td className="px-4 py-2">
                    <span className={`inline-block px-2 py-0.5 rounded text-xs font-medium ${categoryClass(ev.category)}`}>
                      {categoryLabel(ev.category)}
                    </span>
                  </td>
                  <td className="px-4 py-2 text-slate-600 font-mono text-xs">{ev.operation ?? '—'}</td>
                  <td className="px-4 py-2 text-slate-700 font-mono text-xs break-all">{ev.path ?? '—'}</td>
                  <td className="px-4 py-2 text-slate-700 max-w-md truncate" title={ev.summary ?? ''}>
                    {ev.summary ?? (ev.error ? <span className="text-red-700">{ev.error}</span> : '—')}
                  </td>
                  <td className="px-4 py-2 text-slate-600 text-xs">{ev.actor ?? '—'}</td>
                  <td className="px-4 py-2 text-slate-500 text-xs">{ev.remote_addr ?? '—'}</td>
                  <td className="px-4 py-2 text-right">
                    <button
                      onClick={() => setSelected(ev)}
                      className="text-slate-500 hover:text-slate-900"
                      title="View details"
                    >
                      <Eye className="w-4 h-4" />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {/* Pagination */}
        <div className="flex items-center justify-between px-4 py-3 border-t border-slate-200 bg-slate-50 text-xs text-slate-600">
          <span>
            {total === 0 ? 'No events' : `Showing ${page * PAGE_SIZE + 1}–${Math.min(total, (page + 1) * PAGE_SIZE)} of ${total}`}
          </span>
          <div className="flex gap-2">
            <button
              onClick={() => setPage((p) => Math.max(0, p - 1))}
              disabled={page === 0}
              className="px-3 py-1 rounded border border-slate-300 disabled:opacity-40"
            >
              Previous
            </button>
            <span className="px-2 py-1">{page + 1} / {totalPages}</span>
            <button
              onClick={() => setPage((p) => (p + 1 < totalPages ? p + 1 : p))}
              disabled={page + 1 >= totalPages}
              className="px-3 py-1 rounded border border-slate-300 disabled:opacity-40"
            >
              Next
            </button>
          </div>
        </div>
      </div>

      {/* Detail drawer */}
      {selected && (
        <div className="fixed inset-0 bg-black/40 z-50 flex justify-end" onClick={() => setSelected(null)}>
          <div
            className="w-full max-w-lg bg-white h-full overflow-y-auto p-6 shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between mb-4">
              <h3 className="text-lg font-semibold text-slate-900">OpenBao event #{selected.id}</h3>
              <button
                onClick={() => setSelected(null)}
                className="p-1 rounded hover:bg-slate-100"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            <dl className="text-sm space-y-2">
              <div className="flex justify-between gap-4">
                <dt className="text-slate-500">Time</dt>
                <dd className="text-slate-800">{formatTs(selected.timestamp)}</dd>
              </div>
              <div className="flex justify-between gap-4">
                <dt className="text-slate-500">Category</dt>
                <dd>
                  <span className={`inline-block px-2 py-0.5 rounded text-xs font-medium ${categoryClass(selected.category)}`}>
                    {categoryLabel(selected.category)}
                  </span>
                </dd>
              </div>
              <div className="flex justify-between gap-4">
                <dt className="text-slate-500">Operation</dt>
                <dd className="font-mono text-xs">{selected.operation ?? '—'}</dd>
              </div>
              <div className="flex justify-between gap-4">
                <dt className="text-slate-500">Path</dt>
                <dd className="font-mono text-xs text-right break-all">{selected.path ?? '—'}</dd>
              </div>
              <div className="flex justify-between gap-4">
                <dt className="text-slate-500">Status</dt>
                <dd className={selected.success ? 'text-emerald-700' : 'text-red-700'}>
                  {selected.success ? 'Success' : 'Failed'}
                </dd>
              </div>
              <div className="flex justify-between gap-4">
                <dt className="text-slate-500">Actor</dt>
                <dd className="text-slate-800">{selected.actor ?? '—'}</dd>
              </div>
              <div className="flex justify-between gap-4">
                <dt className="text-slate-500">Source IP</dt>
                <dd className="text-slate-800">{selected.remote_addr ?? '—'}</dd>
              </div>
              <div className="flex justify-between gap-4">
                <dt className="text-slate-500">Request ID</dt>
                <dd className="font-mono text-xs text-right break-all">{selected.request_id ?? '—'}</dd>
              </div>
              {selected.summary && (
                <div>
                  <dt className="text-slate-500 mb-1">Summary</dt>
                  <dd className="text-slate-800 break-words">{selected.summary}</dd>
                </div>
              )}
              {selected.error && (
                <div>
                  <dt className="text-slate-500 mb-1">Error</dt>
                  <dd className="text-red-700 bg-red-50 border border-red-200 rounded p-2 text-xs whitespace-pre-wrap break-words">
                    {selected.error}
                  </dd>
                </div>
              )}
            </dl>
          </div>
        </div>
      )}
    </div>
  );
}
