import { useEffect, useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { Plus, Search, Filter, Layers, ChevronLeft } from 'lucide-react';
import api from '../services/api';
import type { Certificate } from '../types';
import CertificateCard from '../components/CertificateCard';

const statusFilters = [
  { value: '', label: 'All' },
  { value: 'valid', label: 'Active' },
  { value: 'pending', label: 'Pending' },
  { value: 'expired', label: 'Expired' },
  { value: 'error', label: 'Error' },
];

const challengeFilters = [
  { value: '', label: 'All types' },
  { value: 'http-01', label: 'HTTP' },
  { value: 'dns-01', label: 'DNS' },
];

export default function Certificates() {
  const [certificates, setCertificates] = useState<Certificate[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [challengeFilter, setChallengeFilter] = useState('');
  // autoGroup + selectedGroup live in the URL so navigating back from a
  // certificate detail page restores the stack view the user came from.
  const [searchParams, setSearchParams] = useSearchParams();
  const autoGroup = searchParams.get('group') !== null;
  const selectedGroup = searchParams.get('group') || null;

  const setAutoGroup = (next: boolean) => {
    setSearchParams((prev) => {
      const sp = new URLSearchParams(prev);
      if (next) sp.set('group', '');
      else sp.delete('group');
      return sp;
    });
  };

  const setSelectedGroup = (group: string | null) => {
    setSearchParams((prev) => {
      const sp = new URLSearchParams(prev);
      sp.set('group', group ?? '');
      return sp;
    });
  };

  const fetchCertificates = () => {
    const params: Record<string, string> = {};
    if (statusFilter) params.status = statusFilter;
    if (search) params.search = search;

    api.get('/certificates', { params }).then((res) => {
      setCertificates(res.data);
      setLoading(false);
    });
  };

  useEffect(() => {
    fetchCertificates();
  }, [statusFilter]);

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    fetchCertificates();
  };

  const displayed = challengeFilter
    ? certificates.filter((c) => c.challenge_type === challengeFilter)
    : certificates;

  // Extract the registered domain (e.g. example.com) from any FQDN.
  const registeredDomain = (cn: string) => {
    const clean = cn.replace(/^\*\./, '');
    const parts = clean.split('.');
    return parts.length >= 2 ? parts.slice(-2).join('.') : clean;
  };

  // Build domain groups from the displayed certs (so existing filters
  // continue to apply inside grouped view as well).
  const groups = useMemo(() => {
    const map = new Map<string, Certificate[]>();
    for (const c of displayed) {
      const key = registeredDomain(c.common_name);
      const arr = map.get(key);
      if (arr) arr.push(c);
      else map.set(key, [c]);
    }
    return [...map.entries()]
      .map(([domain, certs]) => {
        const apex = certs.find((c) => c.common_name === domain) ?? certs[0];
        return { domain, certs, apex };
      })
      .sort((a, b) => a.domain.localeCompare(b.domain));
  }, [displayed]);

  // When grouped + a group is selected, only show that group's certs.
  const groupedDisplayed = autoGroup && selectedGroup
    ? displayed.filter((c) => registeredDomain(c.common_name) === selectedGroup)
    : displayed;

  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-4 mb-8">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Certificates</h1>
          <p className="text-slate-500 mt-1">
            Manage all your SSL/TLS certificates
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={() => {
              setAutoGroup(!autoGroup);
            }}
            title={autoGroup ? 'Disable grouping by registered domain' : 'Group certificates by their registered domain'}
            className={`flex items-center gap-2 px-4 py-2.5 rounded-lg transition-colors font-medium text-sm border ${
              autoGroup
                ? 'bg-slate-700 text-white border-slate-700 hover:bg-slate-800'
                : 'bg-white text-slate-600 border-slate-300 hover:bg-slate-50'
            }`}
          >
            <Layers className="w-4 h-4" />
            Auto group
          </button>
          <Link
            to="/certificates/new"
            className="flex items-center gap-2 bg-emerald-500 text-white px-4 py-2.5 rounded-lg hover:bg-emerald-600 transition-colors font-medium text-sm"
          >
            <Plus className="w-4 h-4" />
            New certificate
          </Link>
        </div>
      </div>

      {/* Filters */}
      <div className="flex flex-col gap-3 mb-6">
        <form onSubmit={handleSearch}>
          <div className="relative">
            <Search className="absolute left-3 top-1/2 transform -translate-y-1/2 w-5 h-5 text-slate-400" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search by domain name..."
              className="w-full pl-10 pr-4 py-2.5 border border-slate-300 rounded-lg focus:ring-2 focus:ring-emerald-500 focus:border-emerald-500 outline-none bg-white"
            />
          </div>
        </form>
        <div className="flex flex-wrap items-center gap-2">
          <Filter className="w-5 h-5 text-slate-400" />
          {statusFilters.map((f) => (
            <button
              key={f.value}
              onClick={() => setStatusFilter(f.value)}
              className={`px-3 py-2 rounded-lg text-sm font-medium transition-colors ${
                statusFilter === f.value
                  ? 'bg-emerald-500 text-white'
                  : 'bg-white text-slate-600 border border-slate-300 hover:bg-slate-50'
              }`}
            >
              {f.label}
            </button>
          ))}
          <span className="text-slate-300">|</span>
          {challengeFilters.map((f) => (
            <button
              key={f.value}
              onClick={() => setChallengeFilter(f.value)}
              className={`px-3 py-2 rounded-lg text-sm font-medium transition-colors ${
                challengeFilter === f.value
                  ? 'bg-slate-700 text-white'
                  : 'bg-white text-slate-600 border border-slate-300 hover:bg-slate-50'
              }`}
            >
              {f.label}
            </button>
          ))}
        </div>
      </div>

      {/* Group breadcrumb */}
      {autoGroup && selectedGroup && (
        <div className="mb-4 flex items-center gap-2 text-sm">
          <button
            onClick={() => setSelectedGroup(null)}
            className="inline-flex items-center gap-1 text-emerald-600 hover:text-emerald-700 font-medium"
          >
            <ChevronLeft className="w-4 h-4" />
            Back to Certificates
          </button>
          <span className="text-slate-400">/</span>
          <span className="text-slate-700 font-medium">{selectedGroup}</span>
          <span className="text-slate-400">({groupedDisplayed.length} certificate{groupedDisplayed.length !== 1 ? 's' : ''})</span>
        </div>
      )}

      {/* Certificate Grid */}
      {loading ? (
        <div className="flex items-center justify-center h-64">
          <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-emerald-500" />
        </div>
      ) : autoGroup && !selectedGroup ? (
        groups.length > 0 ? (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            {groups.map((g) => (
              <CertificateCard
                key={g.domain}
                cert={g.apex}
                titleOverride={g.domain}
                stackCount={g.certs.length}
                onClick={() => setSelectedGroup(g.domain)}
              />
            ))}
          </div>
        ) : (
          <div className="text-center py-16 bg-white rounded-xl border border-slate-200">
            <p className="text-slate-400 text-lg">No certificates found</p>
          </div>
        )
      ) : groupedDisplayed.length > 0 ? (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {groupedDisplayed.map((cert) => (
            <CertificateCard
              key={cert.id}
              cert={cert}
              linkState={autoGroup && selectedGroup ? { fromGroup: selectedGroup } : undefined}
            />
          ))}
        </div>
      ) : (
        <div className="text-center py-16 bg-white rounded-xl border border-slate-200">
          <p className="text-slate-400 text-lg">No certificates found</p>
          {certificates.length > 0 ? (
            <button
              onClick={() => { setStatusFilter(''); setChallengeFilter(''); }}
              className="inline-flex items-center gap-2 mt-4 text-emerald-600 font-medium hover:text-emerald-700"
            >
              Clear filters
            </button>
          ) : (
            <Link
              to="/certificates/new"
              className="inline-flex items-center gap-2 mt-4 text-emerald-600 font-medium hover:text-emerald-700"
            >
              <Plus className="w-4 h-4" />
              Request your first certificate
            </Link>
          )}
        </div>
      )}
    </div>
  );
}
