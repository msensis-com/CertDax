import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { format } from 'date-fns';
import { AlertTriangle, Search, ShieldAlert, TerminalSquare } from 'lucide-react';
import api from '../services/api';
import type { DeploymentTarget } from '../types';

type LogItem = {
  timestamp: string;
  line: string;
};

type Severity = 'error' | 'warning' | 'info';

function classifyLine(line: string): { severity: Severity; is403: boolean } {
  const text = line.toLowerCase();
  const is403 = text.includes('403') || text.includes('permission denied');
  if (
    text.includes('[error]') ||
    text.includes(' error ') ||
    text.startsWith('error:') ||
    text.includes(' failed') ||
    text.includes('exception')
  ) {
    return { severity: 'error', is403 };
  }
  if (text.includes('[warn]') || text.includes(' warning') || text.startsWith('warn:')) {
    return { severity: 'warning', is403 };
  }
  return { severity: 'info', is403 };
}

export default function AgentLogs() {
  const [agents, setAgents] = useState<DeploymentTarget[]>([]);
  const [loadingAgents, setLoadingAgents] = useState(true);
  const [selectedAgentId, setSelectedAgentId] = useState<number | null>(null);

  const [hours, setHours] = useState<number>(168);
  const [loadingLogs, setLoadingLogs] = useState(false);
  const [logs, setLogs] = useState<LogItem[]>([]);

  const [query, setQuery] = useState('');
  const [onlyHighlights, setOnlyHighlights] = useState(false);

  useEffect(() => {
    let cancelled = false;
    const fetchAgents = async () => {
      try {
        const { data } = await api.get('/agents');
        if (cancelled) return;
        const list = (Array.isArray(data) ? data : []) as DeploymentTarget[];
        setAgents(list);
        if (list.length > 0 && selectedAgentId == null) {
          setSelectedAgentId(list[0].id);
        }
      } finally {
        if (!cancelled) setLoadingAgents(false);
      }
    };
    fetchAgents();
    const interval = setInterval(fetchAgents, 30000);
    return () => {
      cancelled = true;
      clearInterval(interval);
    };
  }, [selectedAgentId]);

  useEffect(() => {
    if (!selectedAgentId) return;
    let cancelled = false;
    const fetchLogs = async () => {
      setLoadingLogs(true);
      try {
        const { data } = await api.get(`/agents/${selectedAgentId}/logs/history`, {
          params: { hours, limit: 20000 },
        });
        if (cancelled) return;
        setLogs(Array.isArray(data?.items) ? data.items : []);
      } catch {
        if (!cancelled) setLogs([]);
      } finally {
        if (!cancelled) setLoadingLogs(false);
      }
    };
    fetchLogs();
    return () => {
      cancelled = true;
    };
  }, [selectedAgentId, hours]);

  const filteredLogs = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return logs.filter((item) => {
      const meta = classifyLine(item.line);
      if (onlyHighlights && meta.severity === 'info' && !meta.is403) return false;
      if (!needle) return true;
      return item.line.toLowerCase().includes(needle);
    });
  }, [logs, onlyHighlights, query]);

  const stats = useMemo(() => {
    let errors = 0;
    let warnings = 0;
    let forbidden403 = 0;
    for (const item of logs) {
      const meta = classifyLine(item.line);
      if (meta.severity === 'error') errors += 1;
      if (meta.severity === 'warning') warnings += 1;
      if (meta.is403) forbidden403 += 1;
    }
    return {
      total: logs.length,
      errors,
      warnings,
      forbidden403,
    };
  }, [logs]);

  const selectedAgent = agents.find((a) => a.id === selectedAgentId) || null;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Agent Logs</h1>
          <p className="text-sm text-slate-600 mt-1">
            Historische logs per agent met uitgelichte errors, warnings en 403-events.
          </p>
        </div>
        {selectedAgent && (
          <Link
            to={`/agents/${selectedAgent.id}`}
            className="inline-flex items-center gap-2 px-3 py-2 rounded-lg border border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
          >
            <TerminalSquare className="w-4 h-4" />
            Open agent details
          </Link>
        )}
      </div>

      <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
        <div className="rounded-xl border border-slate-200 bg-white p-4">
          <p className="text-xs uppercase tracking-wide text-slate-500">Total lines</p>
          <p className="text-2xl font-semibold text-slate-900 mt-1">{stats.total}</p>
        </div>
        <div className="rounded-xl border border-rose-200 bg-rose-50 p-4">
          <p className="text-xs uppercase tracking-wide text-rose-600">Errors</p>
          <p className="text-2xl font-semibold text-rose-700 mt-1">{stats.errors}</p>
        </div>
        <div className="rounded-xl border border-amber-200 bg-amber-50 p-4">
          <p className="text-xs uppercase tracking-wide text-amber-700">Warnings</p>
          <p className="text-2xl font-semibold text-amber-700 mt-1">{stats.warnings}</p>
        </div>
        <div className="rounded-xl border border-fuchsia-200 bg-fuchsia-50 p-4">
          <p className="text-xs uppercase tracking-wide text-fuchsia-700">403 / denied</p>
          <p className="text-2xl font-semibold text-fuchsia-700 mt-1">{stats.forbidden403}</p>
        </div>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-4 space-y-4">
        <div className="grid grid-cols-1 lg:grid-cols-4 gap-3">
          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">Agent</label>
            <select
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              value={selectedAgentId ?? ''}
              onChange={(e) => setSelectedAgentId(Number(e.target.value))}
              disabled={loadingAgents || agents.length === 0}
            >
              {agents.map((agent) => (
                <option key={agent.id} value={agent.id}>
                  {agent.name} ({agent.status})
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">Lookback</label>
            <select
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              value={hours}
              onChange={(e) => setHours(Number(e.target.value))}
            >
              <option value={24}>24 uur</option>
              <option value={48}>48 uur</option>
              <option value={168}>1 week</option>
            </select>
          </div>

          <div className="lg:col-span-2">
            <label className="block text-xs font-medium text-slate-600 mb-1">Zoeken in logs</label>
            <div className="relative">
              <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
              <input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Bijv. 403, renew-self, timeout..."
                className="w-full rounded-lg border border-slate-300 pl-9 pr-3 py-2 text-sm"
              />
            </div>
          </div>
        </div>

        <label className="inline-flex items-center gap-2 text-sm text-slate-700">
          <input
            type="checkbox"
            checked={onlyHighlights}
            onChange={(e) => setOnlyHighlights(e.target.checked)}
            className="rounded border-slate-300"
          />
          Alleen uitblinkers tonen (error, warning, 403)
        </label>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white overflow-hidden">
        <div className="px-4 py-3 border-b border-slate-200 flex items-center justify-between">
          <h2 className="font-semibold text-slate-900">Log history</h2>
          <span className="text-xs text-slate-500">{filteredLogs.length} regels zichtbaar</span>
        </div>

        {loadingLogs ? (
          <div className="p-6 text-sm text-slate-500">Logs laden...</div>
        ) : filteredLogs.length === 0 ? (
          <div className="p-6 text-sm text-slate-500">Geen logregels gevonden voor deze filters.</div>
        ) : (
          <div className="max-h-[65vh] overflow-auto">
            <table className="min-w-full text-sm">
              <thead className="bg-slate-50 sticky top-0 z-10">
                <tr>
                  <th className="text-left px-4 py-2 font-medium text-slate-600">Tijd</th>
                  <th className="text-left px-4 py-2 font-medium text-slate-600">Type</th>
                  <th className="text-left px-4 py-2 font-medium text-slate-600">Logregel</th>
                </tr>
              </thead>
              <tbody>
                {filteredLogs.map((item, idx) => {
                  const meta = classifyLine(item.line);
                  const typeBadge = meta.is403
                    ? { text: '403', className: 'bg-fuchsia-100 text-fuchsia-700' }
                    : meta.severity === 'error'
                      ? { text: 'Error', className: 'bg-rose-100 text-rose-700' }
                      : meta.severity === 'warning'
                        ? { text: 'Warning', className: 'bg-amber-100 text-amber-700' }
                        : { text: 'Info', className: 'bg-slate-100 text-slate-700' };

                  const rowAccent = meta.is403
                    ? 'bg-fuchsia-50/50'
                    : meta.severity === 'error'
                      ? 'bg-rose-50/50'
                      : meta.severity === 'warning'
                        ? 'bg-amber-50/50'
                        : '';

                  return (
                    <tr key={`${item.timestamp}-${idx}`} className={`border-t border-slate-100 ${rowAccent}`}>
                      <td className="px-4 py-2 text-xs text-slate-500 whitespace-nowrap align-top">
                        {format(new Date(item.timestamp), 'yyyy-MM-dd HH:mm:ss')}
                      </td>
                      <td className="px-4 py-2 align-top">
                        <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-medium ${typeBadge.className}`}>
                          {meta.is403 ? <ShieldAlert className="w-3 h-3" /> : meta.severity === 'warning' ? <AlertTriangle className="w-3 h-3" /> : null}
                          {typeBadge.text}
                        </span>
                      </td>
                      <td className="px-4 py-2 font-mono text-xs text-slate-800 whitespace-pre-wrap break-words">
                        {item.line}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
