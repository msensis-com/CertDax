import { format, differenceInDays } from 'date-fns';
import { ShieldCheck, AlertTriangle, XCircle, User, Layers } from 'lucide-react';
import { Link } from 'react-router-dom';
import type { Certificate } from '../types';
import StatusBadge from './StatusBadge';

type Props = {
  cert: Certificate;
  linkState?: unknown;
  /** When set, renders as a button instead of a Link. Useful for stack/group cards. */
  onClick?: () => void;
  /** Optional override for the title (e.g. registered domain instead of CN). */
  titleOverride?: string;
  /** Number of certificates inside this stack — shown as a count badge. */
  stackCount?: number;
};

export default function CertificateCard({ cert, linkState, onClick, titleOverride, stackCount }: Props) {
  const daysLeft = cert.expires_at
    ? differenceInDays(new Date(cert.expires_at), new Date())
    : null;

  const getExpiryColor = () => {
    if (daysLeft === null) return 'text-slate-400';
    if (daysLeft <= 0) return 'text-red-600';
    if (daysLeft <= 30) return 'text-amber-600';
    return 'text-emerald-600';
  };

  const getIcon = () => {
    if (cert.status === 'error' || cert.status === 'expired') {
      return <XCircle className="w-10 h-10 text-red-400" />;
    }
    if (daysLeft !== null && daysLeft <= 30) {
      return <AlertTriangle className="w-10 h-10 text-amber-400" />;
    }
    return <ShieldCheck className="w-10 h-10 text-emerald-400" />;
  };

  const cardClass = "block w-full text-left bg-white rounded-xl shadow-sm border border-slate-200 p-6 hover:shadow-md transition-shadow";

  const inner = (
    <>
      <div className="flex items-start gap-3">
        <div className="flex items-start gap-4 flex-1 min-w-0">
          <div className="flex-shrink-0 relative">
            {getIcon()}
            {stackCount !== undefined && (
              <span className="absolute -top-1 -right-1 bg-slate-700 text-white text-[10px] font-semibold rounded-full min-w-[18px] h-[18px] px-1 flex items-center justify-center">
                {stackCount}
              </span>
            )}
          </div>
          <div className="min-w-0">
            <div className="flex items-center gap-2 flex-wrap">
              <h3 className="font-semibold text-slate-900 break-all">{titleOverride ?? cert.common_name}</h3>
              {stackCount !== undefined ? (
                <span className="inline-flex items-center gap-1 text-xs text-slate-500 bg-slate-100 px-1.5 py-0.5 rounded">
                  <Layers className="w-3 h-3" />
                  {stackCount} cert{stackCount !== 1 ? 's' : ''}
                </span>
              ) : (
                <span className="text-xs text-slate-400 font-mono flex-shrink-0">#{cert.id}</span>
              )}
            </div>
            {cert.san_domains && (
              <p className="text-xs text-slate-400 mt-0.5">
                +{JSON.parse(cert.san_domains).length - 1} SAN domains
              </p>
            )}
            <p className="text-sm text-slate-500 mt-1">
              {cert.ca_name || 'Unknown CA'}
            </p>
            {cert.created_by_username && (
              <p className="text-xs text-slate-400 mt-0.5 flex items-center gap-1">
                <User className="w-3 h-3" />
                Requested by {cert.created_by_username}
              </p>
            )}
            {cert.modified_by_username && (
              <p className="text-xs text-slate-400 mt-0.5 flex items-center gap-1">
                <User className="w-3 h-3" />
                Modified by {cert.modified_by_username}
              </p>
            )}
            {!cert.modified_by_username && cert.updated_at && cert.created_at && cert.updated_at !== cert.created_at && (
              <p className="text-xs text-slate-400 mt-0.5 flex items-center gap-1">
                <User className="w-3 h-3" />
                Modified by System (auto-renewal)
              </p>
            )}
          </div>
        </div>
        <div className="flex-shrink-0"><StatusBadge status={cert.status} /></div>
      </div>

      <div className="mt-4 flex items-center justify-between text-sm">
        <div className="space-y-0.5">
          {cert.issued_at && (
            <span className="text-slate-400 block">
              Issued:{' '}
              {format(new Date(cert.issued_at), 'd MMM yyyy')}
            </span>
          )}
          {cert.updated_at && cert.updated_at !== cert.created_at && (
            <span className="text-slate-400 block">
              Last modified:{' '}
              {format(new Date(cert.updated_at), 'd MMM yyyy HH:mm')}
            </span>
          )}
        </div>
        <div className={`font-medium ${getExpiryColor()}`}>
          {daysLeft !== null ? (
            daysLeft <= 0 ? (
              'Expired'
            ) : (
              `${daysLeft} days remaining`
            )
          ) : (
            'No expiry date'
          )}
        </div>
      </div>
    </>
  );

  if (onClick) {
    return (
      <button type="button" onClick={onClick} className={cardClass}>
        {inner}
      </button>
    );
  }

  return (
    <Link
      to={`/certificates/${cert.id}`}
      state={linkState}
      className={cardClass}
    >
      {inner}
    </Link>
  );
}
