import { useEffect, useMemo, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { format } from 'date-fns';
import { AlertTriangle, Search, ShieldAlert, TerminalSquare } from 'lucide-react';
import api from '../services/api';
import type { DeploymentTarget } from '../types';

type LogItem = {
  timestamp: string;
  line: string;
  target_id?: number;
  target_name?: string;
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
  const [showAgentSuggestions, setShowAgentSuggestions] = useState(false);

  const [hours, setHours] = useState<number>(168);
  const [loadingLogs, setLoadingLogs] = useState(false);
  const [logs, setLogs] = useState<LogItem[]>([]);

  const [query, setQuery] = useState('');
  const [showFullLogs, setShowFullLogs] = useState(false);
  const [agentQuery, setAgentQuery] = useState('');
  const [timeFilter, setTimeFilter] = useState('');
  const [agentFilter, setAgentFilter] = useState('');
  const [typeFilter, setTypeFilter] = useState<'all' | '403' | 'error' | 'warning' | 'info'>('all');
  const agentSearchRef = useRef<HTMLDivElement>(null);

  const sortedAgents = useMemo(
    () => [...agents].sort((a, b) => a.name.localeCompare(b.name, undefined, { sensitivity: 'base' })),
    [agents]
  );

  const filteredAgents = useMemo(() => {
    const needle = agentQuery.trim().toLowerCase();
    return sortedAgents.filter((agent) => {
      if (!needle) return true;
      const haystack = [agent.name, agent.hostname, agent.os_type, agent.agent_os ?? '', agent.status]
        .join(' ')
        .toLowerCase();
      return haystack.includes(needle);
    });
  }, [agentQuery, sortedAgents]);

  useEffect(() => {
    let cancelled = false;
    const fetchAgents = async () => {
      try {
        const { data } = await api.get('/agents');
        if (cancelled) return;
        const list = (Array.isArray(data) ? data : []) as DeploymentTarget[];
        const sorted = [...list].sort((a, b) => a.name.localeCompare(b.name, undefined, { sensitivity: 'base' }));
        setAgents(sorted);
        setSelectedAgentId((current) => {
          return current != null && sorted.some((agent) => agent.id === current) ? current : null;
        });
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
  }, []);

  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (agentSearchRef.current && !agentSearchRef.current.contains(event.target as Node)) {
        setShowAgentSuggestions(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  useEffect(() => {
    let cancelled = false;
    const fetchLogs = async () => {
      setLoadingLogs(true);
      try {
        const { data } = await api.get('/agents/logs/history', {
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
  }, [hours]);

  const scopedLogs = useMemo(() => {
    const needle = agentQuery.trim().toLowerCase();
    if (!needle) return logs;

    const allowedIds = new Set(filteredAgents.map((agent) => agent.id));
    return logs.filter((item) => {
      if (item.target_id != null) return allowedIds.has(item.target_id);
      return (item.target_name ?? '').toLowerCase().includes(needle);
    });
  }, [agentQuery, filteredAgents, logs]);

  const hasNameFilter = useMemo(() => {
    const needle = agentQuery.trim().toLowerCase();
    if (!needle) return false;
    return sortedAgents.some((agent) => agent.name.toLowerCase().includes(needle));
  }, [agentQuery, sortedAgents]);

  const allowFullLogs = hasNameFilter;
  const effectiveShowFullLogs = allowFullLogs && showFullLogs;

  const visibilityBaseLogs = useMemo(() => {
    if (effectiveShowFullLogs) return scopedLogs;
    return scopedLogs.filter((item) => {
      const meta = classifyLine(item.line);
      return meta.severity === 'error' || meta.severity === 'warning';
    });
  }, [effectiveShowFullLogs, scopedLogs]);

  const selectedAgent = sortedAgents.find((a) => a.id === selectedAgentId) || null;

  const filteredLogs = useMemo(() => {
    const needle = query.trim().toLowerCase();
    const timeNeedle = timeFilter.trim().toLowerCase();
    const agentNeedle = agentFilter.trim().toLowerCase();
    return visibilityBaseLogs.filter((item) => {
      const meta = classifyLine(item.line);
      if (typeFilter === '403' && !meta.is403) return false;
      if (typeFilter === 'error' && meta.severity !== 'error') return false;
      if (typeFilter === 'warning' && meta.severity !== 'warning') return false;
      if (typeFilter === 'info' && meta.severity !== 'info') return false;

      if (timeNeedle && !item.timestamp.toLowerCase().includes(timeNeedle)) return false;

      const itemAgent = (item.target_name ?? selectedAgent?.name ?? 'Unknown').toLowerCase();
      if (agentNeedle && !itemAgent.includes(agentNeedle)) return false;

      if (!needle) return true;
      return item.line.toLowerCase().includes(needle);
    });
  }, [visibilityBaseLogs, query, timeFilter, agentFilter, typeFilter, selectedAgent]);

  const applySelectedAgent = (agent: DeploymentTarget) => {
    setSelectedAgentId(agent.id);
    setAgentQuery(agent.name);
    setShowAgentSuggestions(false);
  };

  const displayedLogs = useMemo(() => {
    const getAgentName = (item: LogItem) => item.target_name ?? selectedAgent?.name ?? 'Unknown';
    return [...filteredLogs].sort((a, b) => {
      const agentCmp = getAgentName(a).localeCompare(getAgentName(b), undefined, { sensitivity: 'base' });
      if (agentCmp !== 0) return agentCmp;
      const tsCmp = a.timestamp.localeCompare(b.timestamp);
      if (tsCmp !== 0) return tsCmp;
      return a.line.localeCompare(b.line);
    });
  }, [filteredLogs, selectedAgent]);

  const stats = useMemo(() => {
    let errors = 0;
    let warnings = 0;
    let forbidden403 = 0;
    for (const item of visibilityBaseLogs) {
      const meta = classifyLine(item.line);
      if (meta.severity === 'error') errors += 1;
      if (meta.severity === 'warning') warnings += 1;
      if (meta.is403) forbidden403 += 1;
    }
    return {
      total: visibilityBaseLogs.length,
      errors,
      warnings,
      forbidden403,
    };
  }, [visibilityBaseLogs]);

  return (
    <div className="flex h-full min-h-0 flex-col gap-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 dark:text-slate-100">Agent Logs</h1>
          <p className="text-sm text-slate-600 dark:text-slate-400 mt-1">
            Historical logs with highlighted errors, warnings, and 403 events.
          </p>
        </div>
        <div className="flex items-center gap-2">
          {selectedAgent && (
            <Link
              to={`/agents/${selectedAgent.id}`}
              className="inline-flex items-center gap-2 px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-700"
            >
              <TerminalSquare className="w-4 h-4" />
              Open agent details
            </Link>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
        <div className="rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 p-4">
          <p className="text-xs uppercase tracking-wide text-slate-500 dark:text-slate-400">Total lines</p>
          <p className="text-2xl font-semibold text-slate-900 dark:text-slate-100 mt-1">{stats.total}</p>
        </div>
        <div className="rounded-xl border border-rose-200 dark:border-rose-900 bg-rose-50 dark:bg-rose-950/30 p-4">
          <p className="text-xs uppercase tracking-wide text-rose-600 dark:text-rose-300">Errors</p>
          <p className="text-2xl font-semibold text-rose-700 dark:text-rose-200 mt-1">{stats.errors}</p>
        </div>
        <div className="rounded-xl border border-amber-200 dark:border-amber-900 bg-amber-50 dark:bg-amber-950/30 p-4">
          <p className="text-xs uppercase tracking-wide text-amber-700 dark:text-amber-300">Warnings</p>
          <p className="text-2xl font-semibold text-amber-700 dark:text-amber-200 mt-1">{stats.warnings}</p>
        </div>
        <div className="rounded-xl border border-fuchsia-200 dark:border-fuchsia-900 bg-fuchsia-50 dark:bg-fuchsia-950/30 p-4">
          <p className="text-xs uppercase tracking-wide text-fuchsia-700 dark:text-fuchsia-300">403 / denied</p>
          <p className="text-2xl font-semibold text-fuchsia-700 dark:text-fuchsia-200 mt-1">{stats.forbidden403}</p>
        </div>
      </div>

      <div className="rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 p-4 space-y-4">
        <div className="grid grid-cols-1 lg:grid-cols-4 gap-3">
          <div className="relative lg:col-span-2 space-y-2" ref={agentSearchRef}>
            <div className="flex items-center justify-between gap-2">
              <label className="block text-xs font-medium text-slate-600 dark:text-slate-300">Agent search</label>
              <span className="text-xs text-slate-500 dark:text-slate-400">{filteredAgents.length} of {sortedAgents.length}</span>
            </div>
            <div className="relative">
              <Search className="w-4 h-4 text-slate-400 dark:text-slate-500 absolute left-3 top-2.5" />
              <input
                value={agentQuery}
                onChange={(e) => {
                  setAgentQuery(e.target.value);
                  if (!e.target.value.trim()) {
                    setShowFullLogs(false);
                  }
                  setShowAgentSuggestions(true);
                }}
                onFocus={() => setShowAgentSuggestions(true)}
                placeholder="Search name, hostname, or OS..."
                className="w-full rounded-lg border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 placeholder:text-slate-400 dark:placeholder:text-slate-500 pl-9 pr-3 py-2 text-sm"
              />
              {showAgentSuggestions && (
                <div className="absolute left-0 right-0 top-full z-20 mt-1 max-h-56 overflow-auto rounded-lg border border-slate-200 bg-white shadow-lg dark:border-slate-700 dark:bg-slate-900">
                  {loadingAgents ? (
                    <div className="p-3 text-sm text-slate-500 dark:text-slate-400">Loading agents...</div>
                  ) : filteredAgents.length === 0 ? (
                    <div className="p-3 text-sm text-slate-500 dark:text-slate-400">No matching agents.</div>
                  ) : (
                    filteredAgents.slice(0, 12).map((agent) => {
                      const active = agent.id === selectedAgentId;
                      return (
                        <button
                          key={agent.id}
                          type="button"
                          onMouseDown={(e) => {
                            e.preventDefault();
                            applySelectedAgent(agent);
                          }}
                          className={`flex w-full items-center justify-between gap-2 border-b px-3 py-2 text-left text-sm last:border-b-0 ${
                            active
                              ? 'border-emerald-200 bg-emerald-50 text-emerald-900 dark:border-emerald-800 dark:bg-emerald-950/30 dark:text-emerald-100'
                              : 'border-slate-100 hover:bg-slate-50 dark:border-slate-800 dark:hover:bg-slate-800'
                          }`}
                        >
                          <span className="truncate">{agent.name} · {agent.hostname} · {agent.os_type}</span>
                          <span className="text-xs text-slate-400 dark:text-slate-500">#{agent.id}</span>
                        </button>
                      );
                    })
                  )}
                </div>
              )}
            </div>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              {agentQuery.trim()
                ? `Live filtered to ${filteredAgents.length} matching agent(s)`
                : 'Showing combined logs for all agents (warnings/errors only by default)'}
            </p>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-600 dark:text-slate-300 mb-1">Lookback</label>
            <select
              className="w-full rounded-lg border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 px-3 py-2 text-sm"
              value={hours}
              onChange={(e) => setHours(Number(e.target.value))}
            >
              <option value={24}>24 hours</option>
              <option value={48}>48 hours</option>
              <option value={168}>1 week</option>
            </select>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-600 dark:text-slate-300 mb-1">Search logs</label>
            <div className="relative">
              <Search className="w-4 h-4 text-slate-400 dark:text-slate-500 absolute left-3 top-2.5" />
              <input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="E.g. 403, renew-self, timeout..."
                className="w-full rounded-lg border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 placeholder:text-slate-400 dark:placeholder:text-slate-500 pl-9 pr-3 py-2 text-sm"
              />
            </div>
          </div>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-3">
          <div>
            <label className="block text-xs font-medium text-slate-600 dark:text-slate-300 mb-1">Filter time</label>
            <input
              value={timeFilter}
              onChange={(e) => setTimeFilter(e.target.value)}
              placeholder="E.g. 2026-06-11 or 17:12"
              className="w-full rounded-lg border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 placeholder:text-slate-400 dark:placeholder:text-slate-500 px-3 py-2 text-sm"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-600 dark:text-slate-300 mb-1">Filter agent</label>
            <input
              value={agentFilter}
              onChange={(e) => setAgentFilter(e.target.value)}
              placeholder="E.g. DietPi, VPS, Windows"
              className="w-full rounded-lg border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 placeholder:text-slate-400 dark:placeholder:text-slate-500 px-3 py-2 text-sm"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-600 dark:text-slate-300 mb-1">Filter type</label>
            <select
              value={typeFilter}
              onChange={(e) => setTypeFilter(e.target.value as 'all' | '403' | 'error' | 'warning' | 'info')}
              className="w-full rounded-lg border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 px-3 py-2 text-sm"
            >
              <option value="all">All types</option>
              <option value="403">403</option>
              <option value="error">Error</option>
              <option value="warning">Warning</option>
              <option value="info">Info</option>
            </select>
          </div>
        </div>

        <label className="inline-flex items-center gap-2 text-sm text-slate-700 dark:text-slate-300">
          <input
            type="checkbox"
            checked={effectiveShowFullLogs}
            disabled={!allowFullLogs}
            onChange={(e) => setShowFullLogs(e.target.checked)}
            className="rounded border-slate-300 dark:border-slate-600 disabled:opacity-50"
          />
          Show full logs (requires agent name filter)
        </label>
      </div>

      <div className="rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 overflow-hidden flex min-h-0 flex-1 flex-col">
        <div className="px-4 py-3 border-b border-slate-200 dark:border-slate-700 flex items-center justify-between">
          <h2 className="font-semibold text-slate-900 dark:text-slate-100">Log history</h2>
          <span className="text-xs text-slate-500 dark:text-slate-400">{displayedLogs.length} rows visible</span>
        </div>

        {loadingLogs ? (
          <div className="p-6 text-sm text-slate-500 dark:text-slate-400">Loading logs...</div>
        ) : displayedLogs.length === 0 ? (
          <div className="p-6 text-sm text-slate-500 dark:text-slate-400">No log lines found for the current filters.</div>
        ) : (
          <div className="min-h-0 flex-1 overflow-auto">
            <table className="min-w-full text-sm">
              <thead className="bg-slate-50 dark:bg-slate-900 sticky top-0 z-10">
                <tr>
                  <th className="text-left px-4 py-2 font-medium text-slate-600 dark:text-slate-300">Time</th>
                  <th className="text-left px-4 py-2 font-medium text-slate-600 dark:text-slate-300">Agent</th>
                  <th className="text-left px-4 py-2 font-medium text-slate-600 dark:text-slate-300">Type</th>
                  <th className="text-left px-4 py-2 font-medium text-slate-600 dark:text-slate-300">Log line</th>
                </tr>
              </thead>
              <tbody>
                {displayedLogs.map((item, idx) => {
                  const meta = classifyLine(item.line);
                  const typeBadge = meta.is403
                    ? { text: '403', className: 'bg-fuchsia-100 text-fuchsia-700 dark:bg-fuchsia-900/40 dark:text-fuchsia-300' }
                    : meta.severity === 'error'
                      ? { text: 'Error', className: 'bg-rose-100 text-rose-700 dark:bg-rose-900/40 dark:text-rose-300' }
                      : meta.severity === 'warning'
                        ? { text: 'Warning', className: 'bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-300' }
                        : { text: 'Info', className: 'bg-slate-100 text-slate-700 dark:bg-slate-700 dark:text-slate-200' };

                  const rowAccent = meta.is403
                    ? 'bg-fuchsia-50/50 dark:bg-fuchsia-950/20'
                    : meta.severity === 'error'
                      ? 'bg-rose-50/50 dark:bg-rose-950/20'
                      : meta.severity === 'warning'
                        ? 'bg-amber-50/50 dark:bg-amber-950/20'
                        : '';

                  return (
                    <tr key={`${item.timestamp}-${idx}`} className={`border-t border-slate-100 dark:border-slate-700 ${rowAccent}`}>
                      <td className="px-4 py-2 text-xs text-slate-500 dark:text-slate-400 whitespace-nowrap align-top">
                        {format(new Date(item.timestamp), 'yyyy-MM-dd HH:mm:ss')}
                      </td>
                      <td className="px-4 py-2 text-xs text-slate-600 dark:text-slate-300 whitespace-nowrap align-top">
                        {item.target_name ?? selectedAgent?.name ?? 'Unknown'}
                      </td>
                      <td className="px-4 py-2 align-top">
                        <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-medium ${typeBadge.className}`}>
                          {meta.is403 ? <ShieldAlert className="w-3 h-3" /> : meta.severity === 'warning' ? <AlertTriangle className="w-3 h-3" /> : null}
                          {typeBadge.text}
                        </span>
                      </td>
                      <td className="px-4 py-2 font-mono text-xs text-slate-800 dark:text-slate-200 whitespace-pre-wrap break-words">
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
