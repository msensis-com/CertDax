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
  const [showAllAgents, setShowAllAgents] = useState(false);
  const [showAgentPicker, setShowAgentPicker] = useState(false);

  const [hours, setHours] = useState<number>(168);
  const [loadingLogs, setLoadingLogs] = useState(false);
  const [logs, setLogs] = useState<LogItem[]>([]);

  const [query, setQuery] = useState('');
  const [onlyHighlights, setOnlyHighlights] = useState(false);
  const [agentQuery, setAgentQuery] = useState('');
  const [agentOsFilter, setAgentOsFilter] = useState('');
  const agentPickerRef = useRef<HTMLDivElement>(null);

  const sortedAgents = useMemo(
    () => [...agents].sort((a, b) => a.name.localeCompare(b.name, undefined, { sensitivity: 'base' })),
    [agents]
  );

  const filteredAgents = useMemo(() => {
    const needle = agentQuery.trim().toLowerCase();
    return sortedAgents.filter((agent) => {
      if (agentOsFilter && agent.os_type !== agentOsFilter) return false;
      if (!needle) return true;
      const haystack = [agent.name, agent.hostname, agent.os_type, agent.agent_os ?? '', agent.status]
        .join(' ')
        .toLowerCase();
      return haystack.includes(needle);
    });
  }, [agentOsFilter, agentQuery, sortedAgents]);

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
          if (current != null && sorted.some((agent) => agent.id === current)) {
            return current;
          }
          return sorted[0]?.id ?? null;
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
      if (agentPickerRef.current && !agentPickerRef.current.contains(event.target as Node)) {
        setShowAgentPicker(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  useEffect(() => {
    if (!showAllAgents && !selectedAgentId) return;
    let cancelled = false;
    const fetchLogs = async () => {
      setLoadingLogs(true);
      try {
        const endpoint = showAllAgents ? '/agents/logs/history' : `/agents/${selectedAgentId}/logs/history`;
        const { data } = await api.get(endpoint, {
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
  }, [selectedAgentId, hours, showAllAgents]);

  const filteredLogs = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return logs.filter((item) => {
      const meta = classifyLine(item.line);
      if (onlyHighlights && meta.severity === 'info' && !meta.is403) return false;
      if (!needle) return true;
      return item.line.toLowerCase().includes(needle);
    });
  }, [logs, onlyHighlights, query]);

  const selectedAgent = sortedAgents.find((a) => a.id === selectedAgentId) || null;
  const selectedAgentLabel = selectedAgent
    ? `${selectedAgent.name} (${selectedAgent.hostname} · ${selectedAgent.os_type})`
    : 'No agent selected';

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

  const pickerOpenStyle = {
    animation: 'agentLogsPickerIn 180ms ease-out',
  } as const;
  const backdropOpenStyle = {
    animation: 'agentLogsBackdropIn 180ms ease-out',
  } as const;

  return (
    <div className="flex h-full min-h-0 flex-col gap-6">
      <style>{`@keyframes agentLogsPickerIn { from { opacity: 0; transform: translateY(-8px) scale(0.98); } to { opacity: 1; transform: translateY(0) scale(1); } } @keyframes agentLogsBackdropIn { from { opacity: 0; } to { opacity: 1; } }`}</style>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 dark:text-slate-100">Agent Logs</h1>
          <p className="text-sm text-slate-600 dark:text-slate-400 mt-1">
            Historical logs with highlighted errors, warnings, and 403 events.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setShowAllAgents((v) => !v)}
            className={`inline-flex items-center gap-2 px-3 py-2 rounded-lg border text-sm ${
              showAllAgents
                ? 'border-sky-300 dark:border-sky-700 bg-sky-50 dark:bg-sky-900/30 text-sky-700 dark:text-sky-200'
                : 'border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-700'
            }`}
          >
            {showAllAgents ? 'Show selected agent' : 'Show all agents'}
          </button>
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
          <div className="relative lg:col-span-2 space-y-2" ref={agentPickerRef}>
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
                  setShowAgentPicker(true);
                }}
                onFocus={() => setShowAgentPicker(true)}
                placeholder="Search name, hostname, or OS..."
                className="w-full rounded-lg border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 placeholder:text-slate-400 dark:placeholder:text-slate-500 pl-9 pr-3 py-2 text-sm"
              />
            </div>
            <div className="flex flex-wrap gap-2">
              {['', 'linux', 'windows'].map((os) => {
                const label = os === '' ? 'All OS' : os === 'linux' ? 'Linux' : 'Windows';
                const active = agentOsFilter === os;
                return (
                  <button
                    key={os || 'all'}
                    type="button"
                    onClick={() => {
                      setAgentOsFilter(os);
                      setShowAgentPicker(true);
                    }}
                    className={`px-3 py-1.5 rounded-full text-xs font-medium transition ${
                      active
                        ? 'bg-emerald-600 text-white'
                        : 'bg-slate-100 text-slate-700 hover:bg-slate-200 dark:bg-slate-700 dark:text-slate-200 dark:hover:bg-slate-600'
                    }`}
                  >
                    {label}
                  </button>
                );
              })}
              {(agentQuery || agentOsFilter) && (
                <button
                  type="button"
                  onClick={() => {
                    setAgentQuery('');
                    setAgentOsFilter('');
                    setShowAgentPicker(true);
                  }}
                  className="px-3 py-1.5 rounded-full text-xs font-medium bg-fuchsia-50 text-fuchsia-700 hover:bg-fuchsia-100 dark:bg-fuchsia-950/30 dark:text-fuchsia-200 dark:hover:bg-fuchsia-950/50"
                >
                  Clear filters
                </button>
              )}
            </div>
            <div className="flex items-center gap-2 pt-1">
              <button
                type="button"
                onClick={() => setShowAgentPicker((v) => !v)}
                className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
              >
                {showAgentPicker ? 'Hide agents' : 'Browse agents'}
              </button>
              <span className="text-xs text-slate-500 dark:text-slate-400">
                {showAllAgents ? 'Currently showing all agents in the log table' : selectedAgentLabel}
              </span>
            </div>

            {showAgentPicker && (
              <>
                <div style={backdropOpenStyle} className="fixed inset-0 z-30 bg-slate-950/45 backdrop-blur-[1px] lg:hidden" />
                <div
                  style={pickerOpenStyle}
                  className="fixed inset-x-3 top-24 bottom-3 z-40 flex flex-col rounded-xl border border-slate-200 bg-white shadow-2xl dark:border-slate-700 dark:bg-slate-900 lg:absolute lg:inset-x-0 lg:top-full lg:bottom-auto lg:mt-2 lg:block"
                >
                <div className="flex items-center justify-between gap-2 border-b border-slate-100 px-4 py-3 dark:border-slate-800">
                  <div>
                    <p className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">Agent picker</p>
                    <p className="text-sm text-slate-700 dark:text-slate-200">
                      {showAllAgents ? 'All agents are combined in the log view.' : 'Select an agent to show its logs.'}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => setShowAgentPicker(false)}
                    className="rounded-lg px-3 py-2 text-sm font-medium text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
                  >
                    Close
                  </button>
                </div>

                <div className="flex-1 overflow-auto lg:max-h-56">
                  {loadingAgents ? (
                    <div className="p-4 text-sm text-slate-500 dark:text-slate-400">Loading agents...</div>
                  ) : filteredAgents.length === 0 ? (
                    <div className="p-4 text-sm text-slate-500 dark:text-slate-400">No agents match the current filters.</div>
                  ) : (
                    filteredAgents.map((agent) => {
                      const active = agent.id === selectedAgentId;
                      return (
                        <button
                          key={agent.id}
                          type="button"
                          onClick={() => {
                            setSelectedAgentId(agent.id);
                            setShowAllAgents(false);
                            setShowAgentPicker(false);
                          }}
                          disabled={loadingAgents}
                          className={`flex w-full items-center justify-between gap-3 border-b px-4 py-3 text-left last:border-b-0 transition-colors ${
                            active
                              ? 'border-emerald-200 bg-emerald-50 text-emerald-900 dark:border-emerald-800 dark:bg-emerald-950/30 dark:text-emerald-100'
                              : 'border-slate-100 bg-white hover:bg-slate-50 dark:border-slate-800 dark:bg-slate-900 dark:hover:bg-slate-800'
                          }`}
                        >
                          <div className="min-w-0">
                            <div className="flex items-center gap-2 min-w-0">
                              <span className="truncate font-medium">{agent.name}</span>
                              <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-600 dark:bg-slate-700 dark:text-slate-200">
                                {agent.status}
                              </span>
                            </div>
                            <div className="mt-0.5 truncate text-xs text-slate-500 dark:text-slate-400">
                              {agent.hostname} · {agent.os_type}
                            </div>
                          </div>
                          <span className="text-xs text-slate-400 dark:text-slate-500">#{agent.id}</span>
                        </button>
                      );
                    })
                  )}
                </div>
                </div>
              </>
            )}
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

        <div className={`rounded-lg border p-3 ${showAllAgents ? 'border-sky-200 bg-sky-50/60 dark:border-sky-800 dark:bg-sky-950/20' : 'border-slate-200 bg-slate-50 dark:border-slate-700 dark:bg-slate-900/30'}`}>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">Agent picker</p>
              <p className="text-sm text-slate-700 dark:text-slate-200">
                {showAllAgents ? 'All agents are combined in the log view.' : selectedAgentLabel}
              </p>
            </div>
            <button
              type="button"
              onClick={() => setShowAgentPicker((v) => !v)}
              className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
            >
              {showAgentPicker ? 'Hide agents' : 'Browse agents'}
            </button>
          </div>
        </div>

        <label className="inline-flex items-center gap-2 text-sm text-slate-700 dark:text-slate-300">
          <input
            type="checkbox"
            checked={onlyHighlights}
            onChange={(e) => setOnlyHighlights(e.target.checked)}
            className="rounded border-slate-300 dark:border-slate-600"
          />
          Only highlights (error, warning, 403)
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
