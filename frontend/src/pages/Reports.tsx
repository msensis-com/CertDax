import { useEffect, useState } from 'react';
import { Download, FileText, RefreshCw, Trash2, Eye, AlertCircle, CheckCircle2, ArrowLeft } from 'lucide-react';
import api from '../services/api';
import PdfViewer from '../components/PdfViewer';

interface MonthlyReport {
  id: number;
  year: number;
  month: number;
  generated_at: string;
  generated_by_user_id: number | null;
  file_size: number;
  summary: string | null;
}

const MONTHS = [
  'January', 'February', 'March', 'April', 'May', 'June',
  'July', 'August', 'September', 'October', 'November', 'December',
];

function formatBytes(n: number): string {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / 1024 / 1024).toFixed(1)} MB`;
}

function previousMonth(): { year: number; month: number } {
  const now = new Date();
  const d = new Date(now.getFullYear(), now.getMonth() - 1, 1);
  return { year: d.getFullYear(), month: d.getMonth() + 1 };
}

export default function Reports() {
  const [reports, setReports] = useState<MonthlyReport[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  const initial = previousMonth();
  const [year, setYear] = useState(initial.year);
  const [month, setMonth] = useState(initial.month);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [previewLabel, setPreviewLabel] = useState<string>('');
  const [periods, setPeriods] = useState<{ year: number; month: number }[]>([]);

  const load = async () => {
    setLoading(true);
    try {
      const { data } = await api.get<MonthlyReport[]>('/reports');
      setReports(data);
    } catch {
      setError('Could not load reports.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  useEffect(() => {
    api
      .get<{ year: number; month: number }[]>('/reports/periods')
      .then(({ data }) => {
        setPeriods(data);
        // If the default selection (previous month) has no data, pick the
        // most recent period that does so the dropdowns aren't stuck on a
        // disabled value.
        if (data.length > 0) {
          const exists = data.some((p) => p.year === initial.year && p.month === initial.month);
          if (!exists) {
            setYear(data[0].year);
            setMonth(data[0].month);
          }
        }
      })
      .catch(() => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleGenerate = async () => {
    setError('');
    setSuccess('');
    setBusy(true);
    try {
      await api.post('/reports/generate', { year, month }, { timeout: 300_000 });
      setSuccess(`Report for ${MONTHS[month - 1]} ${year} generated.`);
      await load();
    } catch (err: unknown) {
      const e = err as { response?: { data?: { detail?: string } } };
      setError(e.response?.data?.detail || 'Failed to generate report.');
    } finally {
      setBusy(false);
    }
  };

  const downloadBlob = async (url: string, filename: string) => {
    const res = await api.get(url, { responseType: 'blob', timeout: 300_000 });
    const blobUrl = window.URL.createObjectURL(res.data as Blob);
    const a = document.createElement('a');
    a.href = blobUrl;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.URL.revokeObjectURL(blobUrl);
  };

  const handleDownload = async (r: MonthlyReport) => {
    try {
      await downloadBlob(`/reports/${r.id}/download`, `certdax-report-${r.year}-${String(r.month).padStart(2, '0')}.pdf`);
    } catch {
      setError('Download failed.');
    }
  };

  const handlePreview = async () => {
    setError('');
    try {
      const res = await api.get('/reports/preview', {
        params: { year, month },
        responseType: 'blob',
        timeout: 300_000,
      });
      const blob = res.data as Blob;
      const blobUrl = window.URL.createObjectURL(blob);
      if (previewUrl) window.URL.revokeObjectURL(previewUrl);
      setPreviewUrl(blobUrl);
      setPreviewLabel(`${MONTHS[month - 1]} ${year}`);
    } catch {
      setError('Preview failed.');
    }
  };

  const handleArchivePreview = async (r: MonthlyReport) => {
    setError('');
    try {
      const res = await api.get(`/reports/${r.id}/download`, { responseType: 'blob', timeout: 300_000 });
      const blob = res.data as Blob;
      const blobUrl = window.URL.createObjectURL(blob);
      if (previewUrl) window.URL.revokeObjectURL(previewUrl);
      setPreviewUrl(blobUrl);
      setPreviewLabel(`${MONTHS[r.month - 1]} ${r.year}`);
    } catch {
      setError('Preview failed.');
    }
  };

  const closePreview = () => {
    if (previewUrl) window.URL.revokeObjectURL(previewUrl);
    setPreviewUrl(null);
    setPreviewLabel('');
  };

  useEffect(() => {
    return () => {
      if (previewUrl) window.URL.revokeObjectURL(previewUrl);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleDelete = async (r: MonthlyReport) => {
    if (!confirm(`Delete the report for ${MONTHS[r.month - 1]} ${r.year}?`)) return;
    try {
      await api.delete(`/reports/${r.id}`);
      await load();
    } catch {
      setError('Delete failed.');
    }
  };

  const now = new Date();
  const fallbackYears: number[] = [];
  for (let y = now.getFullYear(); y >= now.getFullYear() - 5; y--) fallbackYears.push(y);

  // Show only months/years that actually appear in the period catalog.
  // When a year is selected we narrow the months to that year (and vice
  // versa) so admins can't pick a combination that has no data. If the
  // catalog is empty we fall back to the rolling lists so the page is
  // still usable on a fresh install.
  const hasPeriods = periods.length > 0;
  const availableYears: number[] = hasPeriods
    ? Array.from(
        new Set(periods.filter((p) => p.month === month).map((p) => p.year)),
      ).sort((a, b) => b - a)
    : fallbackYears;
  const availableMonths: number[] = hasPeriods
    ? Array.from(
        new Set(periods.filter((p) => p.year === year).map((p) => p.month)),
      ).sort((a, b) => a - b)
    : Array.from({ length: 12 }, (_, i) => i + 1);
  // If the current filters narrow to nothing (e.g. user picked a month not
  // present in the chosen year), fall back to all distinct values.
  const allYears = Array.from(new Set(periods.map((p) => p.year))).sort((a, b) => b - a);
  const allMonths = Array.from(new Set(periods.map((p) => p.month))).sort((a, b) => a - b);
  const yearList = availableYears.length > 0 ? availableYears : (hasPeriods ? allYears : fallbackYears);
  const monthList = availableMonths.length > 0 ? availableMonths : (hasPeriods ? allMonths : Array.from({ length: 12 }, (_, i) => i + 1));

  if (previewUrl) {
    return (
      <div className="space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-bold text-slate-900 flex items-center gap-2">
              <FileText className="w-6 h-6 text-emerald-500" />
              {previewLabel} preview
            </h1>
            <p className="text-sm text-slate-500 mt-1">
              On-the-fly PDF preview. Use Generate &amp; store on the previous
              page to keep this report in the archive.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <a
              href={previewUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="hidden sm:inline-flex items-center gap-2 bg-white border border-slate-300 hover:bg-slate-50 text-slate-700 px-4 py-2 rounded-lg text-sm font-medium transition-colors"
            >
              <Eye className="w-4 h-4" />
              Open
            </a>
            <a
              href={previewUrl}
              download={`certdax-report-${previewLabel.replace(/\s+/g, '-').toLowerCase()}.pdf`}
              className="inline-flex items-center gap-2 bg-white border border-slate-300 hover:bg-slate-50 text-slate-700 px-4 py-2 rounded-lg text-sm font-medium transition-colors"
            >
              <Download className="w-4 h-4" />
              <span className="hidden sm:inline">Download</span>
            </a>
            <button
              type="button"
              onClick={closePreview}
              className="flex items-center gap-2 bg-white border border-slate-300 hover:bg-slate-50 text-slate-700 px-4 py-2 rounded-lg text-sm font-medium transition-colors"
            >
              <ArrowLeft className="w-4 h-4" />
              Back
            </button>
          </div>
        </div>
        <div className="bg-white rounded-xl shadow-sm border border-slate-200 overflow-hidden">
          <PdfViewer
            url={previewUrl}
            downloadName={`certdax-report-${previewLabel.replace(/\s+/g, '-').toLowerCase()}.pdf`}
          />
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900 flex items-center gap-2">
          <FileText className="w-6 h-6 text-emerald-500" />
          Monthly reports
        </h1>
        <p className="text-sm text-slate-500 mt-1">
          Download a PDF summary of certificate activity and deployments.
          Reports for the previous month are generated automatically on the
          1st and emailed to administrators. Audit log activity is exported
          separately from the Audit log page.
        </p>
      </div>

      {error && (
        <div className="flex items-start gap-2 bg-red-50 border border-red-200 text-red-800 px-4 py-3 rounded-lg text-sm">
          <AlertCircle className="w-5 h-5 shrink-0 mt-0.5" />
          <span>{error}</span>
        </div>
      )}
      {success && (
        <div className="flex items-start gap-2 bg-emerald-50 border border-emerald-200 text-emerald-800 px-4 py-3 rounded-lg text-sm">
          <CheckCircle2 className="w-5 h-5 shrink-0 mt-0.5" />
          <span>{success}</span>
        </div>
      )}

      <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-6">
        <h2 className="text-lg font-semibold text-slate-900 mb-4">Generate report</h2>
        <div className="flex flex-wrap items-end gap-3">
          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">Month</label>
            <select
              value={month}
              onChange={(e) => setMonth(parseInt(e.target.value))}
              className="border border-slate-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500"
            >
              {monthList.map((m) => (
                <option key={m} value={m}>
                  {MONTHS[m - 1]}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">Year</label>
            <select
              value={year}
              onChange={(e) => setYear(parseInt(e.target.value))}
              className="border border-slate-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500"
            >
              {yearList.map((y) => (
                <option key={y} value={y}>
                  {y}
                </option>
              ))}
            </select>
          </div>
          <button
            type="button"
            onClick={handlePreview}
            className="flex items-center gap-2 bg-white border border-slate-300 hover:bg-slate-50 text-slate-700 px-4 py-2 rounded-lg text-sm font-medium transition-colors"
          >
            <Eye className="w-4 h-4" />
            Preview
          </button>
          <button
            type="button"
            onClick={handleGenerate}
            disabled={busy}
            className="flex items-center gap-2 bg-emerald-500 hover:bg-emerald-600 disabled:bg-emerald-300 text-white px-4 py-2 rounded-lg text-sm font-medium transition-colors"
          >
            <RefreshCw className={`w-4 h-4 ${busy ? 'animate-spin' : ''}`} />
            {busy ? 'Generating...' : 'Generate & store'}
          </button>
        </div>
        <p className="text-xs text-slate-500 mt-3">
          <strong>Preview</strong> renders the PDF on the fly without storing it.
          <strong className="ml-2">Generate &amp; store</strong> persists the
          report so it appears in the archive below.
        </p>
      </div>

      <div className="bg-white rounded-xl shadow-sm border border-slate-200">
        <div className="px-6 py-4 border-b border-slate-200 flex items-center justify-between">
          <h2 className="text-lg font-semibold text-slate-900">Archive</h2>
          <button
            type="button"
            onClick={load}
            className="text-xs text-slate-500 hover:text-slate-700 flex items-center gap-1"
          >
            <RefreshCw className="w-3 h-3" />
            Refresh
          </button>
        </div>
        {loading ? (
          <div className="p-6 text-sm text-slate-500">Loading...</div>
        ) : reports.length === 0 ? (
          <div className="p-6 text-sm text-slate-500">
            No reports stored yet. Generate one above or wait for the next
            automated run.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-xs uppercase text-slate-500 bg-slate-50">
                <tr>
                  <th className="px-6 py-3 text-left">Period</th>
                  <th className="px-6 py-3 text-left">Generated</th>
                  <th className="px-6 py-3 text-left">Summary</th>
                  <th className="px-6 py-3 text-right">Size</th>
                  <th className="px-6 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {reports.map((r) => (
                  <tr key={r.id} className="hover:bg-slate-50">
                    <td className="px-6 py-3 font-medium text-slate-900">
                      {MONTHS[r.month - 1]} {r.year}
                    </td>
                    <td className="px-6 py-3 text-slate-600">
                      {new Date(r.generated_at).toLocaleString()}
                    </td>
                    <td className="px-6 py-3 text-slate-600 text-xs">
                      {r.summary || '—'}
                    </td>
                    <td className="px-6 py-3 text-right text-slate-600">
                      {formatBytes(r.file_size)}
                    </td>
                    <td className="px-6 py-3 text-right">
                      <div className="flex items-center justify-end gap-3">
                        <button
                          type="button"
                          onClick={() => handleArchivePreview(r)}
                          className="inline-flex items-center gap-1 text-slate-600 hover:text-slate-800 text-xs font-medium"
                        >
                          <Eye className="w-3.5 h-3.5" />
                          Preview
                        </button>
                        <button
                          type="button"
                          onClick={() => handleDownload(r)}
                          className="inline-flex items-center gap-1 text-emerald-600 hover:text-emerald-700 text-xs font-medium"
                        >
                          <Download className="w-3.5 h-3.5" />
                          Download
                        </button>
                        <button
                          type="button"
                          onClick={() => handleDelete(r)}
                          className="inline-flex items-center gap-1 text-red-500 hover:text-red-600 text-xs font-medium"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                          Delete
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
