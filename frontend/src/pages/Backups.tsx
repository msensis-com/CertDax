import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  ArrowLeft,
  Archive,
  RefreshCw,
  Save,
  AlertCircle,
  CheckCircle,
  Copy,
  RotateCcw,
  HardDrive,
} from 'lucide-react';
import api from '../services/api';

interface Snapshot {
  name: string;
  size: number;
  mtime: number;
}

interface JobState {
  state: string;
  kind?: string;
  step?: string;
  log?: string[];
}

function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  const units = ['KB', 'MB', 'GB', 'TB'];
  let v = bytes / 1024;
  let i = 0;
  while (v >= 1024 && i < units.length - 1) {
    v /= 1024;
    i++;
  }
  return `${v.toFixed(1)} ${units[i]}`;
}

export default function Backups() {
  const navigate = useNavigate();
  const [enabled, setEnabled] = useState<boolean | null>(null);
  const [kubernetes, setKubernetes] = useState(false);
  const [loading, setLoading] = useState(true);
  const [snapshots, setSnapshots] = useState<Snapshot[]>([]);
  const [keep, setKeep] = useState<number>(7);
  const [keepInput, setKeepInput] = useState<string>('7');
  const [savingKeep, setSavingKeep] = useState(false);
  const [job, setJob] = useState<JobState | null>(null);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [restoreFor, setRestoreFor] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  const loadSnapshots = () => {
    api.get('/system/backups')
      .then(({ data }) => setSnapshots(data.snapshots || []))
      .catch(() => setSnapshots([]));
  };

  useEffect(() => {
    api.get('/system/update/available')
      .then(({ data }) => {
        setEnabled(!!data.enabled);
        setKubernetes(!!data.kubernetes);
        if (data.enabled) {
          loadSnapshots();
          api.get('/system/backups/retention')
            .then(({ data: r }) => { setKeep(r.keep); setKeepInput(String(r.keep)); })
            .catch(() => {});
        }
      })
      .catch(() => setEnabled(false))
      .finally(() => setLoading(false));
  }, []);

  // Poll job progress while a snapshot is running.
  useEffect(() => {
    if (!job || job.state !== 'running') return;
    const iv = setInterval(() => {
      api.get('/system/update/status')
        .then(({ data }) => {
          setJob({ state: data.state, kind: data.kind, step: data.step, log: data.log || [] });
          if (data.state !== 'running') {
            clearInterval(iv);
            if (data.state === 'success') {
              setSuccess('Snapshot created.');
              loadSnapshots();
            } else {
              setError('Snapshot failed. Check the log below.');
            }
          }
        })
        .catch(() => {});
    }, 2000);
    return () => clearInterval(iv);
  }, [job?.state]);

  const saveRetention = async () => {
    setError('');
    setSuccess('');
    const n = parseInt(keepInput, 10);
    if (Number.isNaN(n) || n < 0 || n > 365) {
      setError('Retention must be a whole number between 0 and 365.');
      return;
    }
    setSavingKeep(true);
    try {
      const { data } = await api.put('/system/backups/retention', { keep: n });
      setKeep(data.keep);
      setKeepInput(String(data.keep));
      setSuccess('Retention saved.');
    } catch {
      setError('Failed to save retention.');
    } finally {
      setSavingKeep(false);
    }
  };

  const createSnapshot = async () => {
    setError('');
    setSuccess('');
    try {
      await api.post('/system/backups/snapshot');
      setJob({ state: 'running', kind: 'snapshot', step: 'snapshot', log: [] });
    } catch (e: unknown) {
      const err = e as { response?: { status?: number; data?: { detail?: string } } };
      if (err?.response?.status === 409) {
        setError('A job is already in progress.');
      } else {
        setError(err?.response?.data?.detail || 'Failed to start snapshot.');
      }
    }
  };

  const restoreCommand = (name: string) => `make restore FILE=backups/${name} FORCE=1`;

  const copyCommand = async (name: string) => {
    try {
      await navigator.clipboard.writeText(restoreCommand(name));
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      /* clipboard may be unavailable over plain http */
    }
  };

  if (loading) {
    return <div className="text-slate-500">Loading…</div>;
  }

  return (
    <div>
      <div className="mb-8">
        <button
          type="button"
          onClick={() => navigate('/settings')}
          className="mb-3 inline-flex items-center gap-1.5 text-sm text-slate-500 hover:text-slate-700 transition-colors"
        >
          <ArrowLeft className="w-4 h-4" />
          Back to settings
        </button>
        <h1 className="text-2xl font-bold text-slate-900 flex items-center gap-3">
          <Archive className="w-7 h-7 text-slate-500" />
          Backups &amp; Restore
        </h1>
        <p className="text-slate-500 mt-1">
          {kubernetes
            ? 'On Kubernetes, backups and restores are the job of the cluster, not of CertDax.'
            : 'Full snapshots of all CertDax state. One is taken automatically before every in-place update.'}
        </p>
      </div>

      {success && (
        <div className="mb-6 flex items-center gap-2 bg-emerald-50 text-emerald-700 px-4 py-3 rounded-lg text-sm">
          <CheckCircle className="w-4 h-4 flex-shrink-0" />
          {success}
        </div>
      )}
      {error && (
        <div className="mb-6 flex items-center gap-2 bg-red-50 text-red-700 px-4 py-3 rounded-lg text-sm">
          <AlertCircle className="w-4 h-4 flex-shrink-0" />
          {error}
        </div>
      )}

      {enabled === false ? (
        <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-6">
          <div className="flex items-start gap-3">
            <div className="w-10 h-10 shrink-0 bg-slate-100 rounded-lg flex items-center justify-center">
              <HardDrive className="w-5 h-5 text-slate-500" />
            </div>
            {kubernetes ? (
            <div className="text-sm text-slate-600 space-y-2">
              <p className="font-semibold text-slate-900">Backups are handled by your Kubernetes cluster.</p>
              <p>
                CertDax does not make or restore backups itself when it runs from the Helm chart. Use your
                cluster&apos;s backup tooling (for example Velero, CSI volume snapshots or your storage platform)
                and make sure it covers the release namespace:
              </p>
              <ul className="list-disc pl-5 space-y-1">
                <li>the PostgreSQL volume (or your external database),</li>
                <li>the OpenBao data volume,</li>
                <li>
                  the <code className="px-1 bg-slate-100 rounded">&lt;release&gt;-openbao-keys</code> Secret. Keep
                  it offline and apart from the volume backups; without it a restored OpenBao cannot be unsealed.
                </li>
              </ul>
              <p className="text-slate-500">
                Take a backup before every <code className="px-1 bg-slate-100 rounded">helm upgrade</code>:{' '}
                <code className="px-1 bg-slate-100 rounded">helm rollback</code> restores the manifests, not your data.
              </p>
            </div>
            ) : (
            <div className="text-sm text-slate-600 space-y-2">
              <p className="font-semibold text-slate-900">Managed backups are not enabled for this deployment.</p>
              <p>
                In-app snapshots require the opt-in docker-compose <code className="px-1 bg-slate-100 rounded">updater</code> profile.
                You can still create and restore snapshots from the host with:
              </p>
              <pre className="bg-slate-900 text-slate-100 rounded-lg p-3 text-xs overflow-x-auto">{`make snapshot
make restore FILE=backups/<stamp>.tar FORCE=1`}</pre>
            </div>
            )}
          </div>
        </div>
      ) : (
        <div className="space-y-6">
          {/* Retention + create */}
          <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-6">
            <div className="flex flex-wrap items-end justify-between gap-4">
              <div>
                <h2 className="text-lg font-semibold text-slate-900">Retention</h2>
                <p className="text-sm text-slate-500 mb-3">
                  Keep this many of the most recent snapshots. Older ones are pruned after each snapshot. 0 disables count-based pruning.
                </p>
                <div className="flex items-center gap-2">
                  <input
                    type="number"
                    min={0}
                    max={365}
                    value={keepInput}
                    onChange={(e) => setKeepInput(e.target.value)}
                    className="w-24 px-3 py-2 border border-slate-300 rounded-lg text-sm"
                  />
                  <button
                    type="button"
                    onClick={saveRetention}
                    disabled={savingKeep || keepInput === String(keep)}
                    className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg text-sm font-medium bg-emerald-600 text-white hover:bg-emerald-700 disabled:opacity-50"
                  >
                    <Save className="w-4 h-4" />
                    Save
                  </button>
                </div>
              </div>
              <button
                type="button"
                onClick={createSnapshot}
                disabled={job?.state === 'running'}
                className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium bg-slate-800 text-white hover:bg-slate-900 disabled:opacity-50"
              >
                <RefreshCw className={`w-4 h-4 ${job?.state === 'running' ? 'animate-spin' : ''}`} />
                {job?.state === 'running' ? 'Working…' : 'Create snapshot now'}
              </button>
            </div>

            {job && (
              <div className="mt-4 rounded-lg bg-slate-900 border border-slate-700 p-3">
                <p className="text-xs font-medium text-slate-300 mb-1">
                  {job.state === 'running' && `Snapshot in progress… (${job.step || 'starting'})`}
                  {job.state === 'success' && 'Snapshot complete.'}
                  {job.state === 'failed' && 'Snapshot failed.'}
                </p>
                {job.log && job.log.length > 0 && (
                  <pre className="mt-1 max-h-40 overflow-y-auto text-[11px] leading-snug text-slate-400 whitespace-pre-wrap break-words m-0">
                    {job.log.slice(-40).join('\n')}
                  </pre>
                )}
              </div>
            )}
          </div>

          {/* Snapshot list */}
          <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-6">
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-lg font-semibold text-slate-900">Available snapshots</h2>
              <button
                type="button"
                onClick={loadSnapshots}
                className="inline-flex items-center gap-1.5 text-sm text-slate-500 hover:text-slate-700"
              >
                <RefreshCw className="w-4 h-4" />
                Refresh
              </button>
            </div>

            {snapshots.length === 0 ? (
              <p className="text-sm text-slate-500">No snapshots yet. Create one above, or run <code className="px-1 bg-slate-100 rounded">make snapshot</code> on the host.</p>
            ) : (
              <div className="divide-y divide-slate-100">
                {snapshots.map((s) => (
                  <div key={s.name} className="py-3">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <div className="min-w-0">
                        <p className="text-sm font-medium text-slate-900 truncate">{s.name}</p>
                        <p className="text-xs text-slate-500">
                          {new Date(s.mtime * 1000).toLocaleString()} · {formatSize(s.size)}
                        </p>
                      </div>
                      <button
                        type="button"
                        onClick={() => setRestoreFor(restoreFor === s.name ? null : s.name)}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-medium text-amber-700 bg-amber-50 hover:bg-amber-100"
                      >
                        <RotateCcw className="w-4 h-4" />
                        Restore
                      </button>
                    </div>

                    {restoreFor === s.name && (
                      <div className="mt-3 rounded-lg bg-amber-50 border border-amber-200 p-3">
                        <p className="text-xs text-amber-800 mb-2">
                          Restore is a <strong>destructive</strong> rollback: it stops the stack and overwrites the live
                          data. For safety it runs from the host. Copy and run this on the CertDax server:
                        </p>
                        <div className="flex items-center gap-2">
                          <code className="flex-1 bg-slate-900 text-slate-100 rounded px-3 py-2 text-xs overflow-x-auto">
                            {restoreCommand(s.name)}
                          </code>
                          <button
                            type="button"
                            onClick={() => copyCommand(s.name)}
                            className="inline-flex items-center gap-1 px-2.5 py-2 rounded-lg text-xs font-medium bg-slate-200 text-slate-700 hover:bg-slate-300"
                          >
                            <Copy className="w-3.5 h-3.5" />
                            {copied ? 'Copied' : 'Copy'}
                          </button>
                        </div>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
