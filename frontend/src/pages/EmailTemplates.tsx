import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Mail,
  Save,
  RotateCcw,
  Loader2,
  CheckCircle,
  AlertCircle,
  ChevronDown,
  ChevronRight,
  Eye,
  Code,
  Info,
  Users,
  ArrowLeft,
} from 'lucide-react';
import api from '../services/api';

type RecipientsMode = 'admins' | 'group' | 'everyone' | 'personal';

interface EmailTemplate {
  key: string;
  subject: string;
  body_html: string;
  is_custom: boolean;
  variables: string[];
  recipients_mode: RecipientsMode;
  recipient_user_ids: number[];
}

interface UserOption {
  id: number;
  email: string;
  display_name?: string | null;
  is_admin?: boolean;
}

const RECIPIENT_MODE_LABELS: Record<RecipientsMode, string> = {
  admins: 'Administrators',
  group: 'Group (default)',
  everyone: 'Everyone',
  personal: 'Specific users',
};

const RECIPIENT_MODE_DESCRIPTIONS: Record<RecipientsMode, string> = {
  admins: 'Send only to users with administrator privileges.',
  group: 'Send to members of the resource\'s group plus groups it has been shared with (default behaviour).',
  everyone: 'Send to all group members and all administrators.',
  personal: 'Send only to the explicitly selected users below.',
};

const TEMPLATE_LABELS: Record<string, string> = {
  password_reset: 'Password Reset',
  certificate_requested: 'Certificate Requested',
  certificate_issued: 'Certificate Issued',
  certificate_renewed: 'Certificate Renewed',
  certificate_revoked: 'Certificate Revoked',
  certificate_error: 'Certificate Error',
  certificate_expired: 'Certificate Expired',
  certificate_deleted: 'Certificate Deleted',
  selfsigned_created: 'Self-Signed Created',
  selfsigned_renewed: 'Self-Signed Renewed',
  selfsigned_deleted: 'Self-Signed Deleted',
  selfsigned_expired: 'Self-Signed Expired',
  operator_outdated: 'Kubernetes Operator Outdated',
  new_version_available: 'New Version Available',
  deployment_succeeded: 'Deployment Succeeded',
  deployment_failed: 'Deployment Failed',
};

const TEMPLATE_DESCRIPTIONS: Record<string, string> = {
  password_reset: 'Sent when a user requests a password reset',
  certificate_requested: 'Sent when a new certificate is requested',
  certificate_issued: 'Sent when a certificate is successfully issued',
  certificate_renewed: 'Sent when a certificate is renewed',
  certificate_revoked: 'Sent when a certificate is revoked',
  certificate_error: 'Sent when a certificate request fails',
  certificate_expired: 'Sent when a certificate expires',
  certificate_deleted: 'Sent when a certificate is deleted',
  selfsigned_created: 'Sent when a self-signed certificate is created',
  selfsigned_renewed: 'Sent when a self-signed certificate is renewed',
  selfsigned_deleted: 'Sent when a self-signed certificate is deleted',
  selfsigned_expired: 'Sent when a self-signed certificate expires',
  operator_outdated: 'Sent when a Kubernetes Operator is a major version behind CertDax',
  new_version_available: 'Sent to admins when a new CertDax version is available',
  deployment_succeeded: 'Sent when a certificate is successfully deployed to an agent or Kubernetes operator',
  deployment_failed: 'Sent when a certificate deployment to an agent or Kubernetes operator fails',
};

const VARIABLE_DESCRIPTIONS: Record<string, string> = {
  username: 'The full name or username of the account holder',
  reset_url: 'The unique URL where the user can reset their password',
  release_url: 'Link to the release notes for the new CertDax version',
  common_name: 'The primary domain name (CN) of the certificate, e.g. example.com',
  operator_name: 'The display name of the Kubernetes Operator registration',
  operator_version: 'The version the Kubernetes Operator is currently running',
  current_version: 'The CertDax version currently installed on this server',
  latest_version: 'The newest available CertDax release version',
  requested_by: 'The user who initiated the certificate request',
  requested_at: 'The date and time the certificate was requested',
  expires_at: 'The date when the certificate expires',
  issued_by: 'The user or system that triggered the issuance',
  issued_at: 'The date and time the certificate was issued',
  renewed_by: 'The user or system that triggered the renewal',
  renewed_at: 'The date and time the certificate was renewed',
  created_by: 'The user who created the self-signed certificate',
  created_at: 'The date and time the certificate was created',
  deleted_by: 'The user who deleted the certificate',
  deleted_at: 'The date and time the certificate was deleted',
  validity_days: 'The number of days the certificate is valid for',
  error_message: 'The technical error message explaining what went wrong',
  target_name: 'Name of the deployment target (agent or operator) the certificate was deployed to',
  target_type: 'Type of the deployment target, e.g. "Agent" or "K8s Operator"',
  deployed_at: 'The date and time the certificate was deployed',
  failed_at: 'The date and time the deployment failed',
};

// Base wrapper template shown for reference
const BASE_WRAPPER = `<div style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; max-width: 600px; margin: 0 auto; padding: 20px;">
  <div style="background: #0f172a; color: white; padding: 20px 24px; border-radius: 12px 12px 0 0;">
    <h2 style="margin: 0; font-size: 18px;">🔒 CertDax</h2>
  </div>
  <div style="background: #ffffff; border: 1px solid #e2e8f0; border-top: none; padding: 24px; border-radius: 0 0 12px 12px;">
    <h3 style="margin-top: 0; color: #1e293b;">[Title from subject]</h3>
    <!-- Your template content goes here -->
    <hr style="border: none; border-top: 1px solid #e2e8f0; margin: 20px 0;" />
    <p style="font-size: 12px; color: #94a3b8; margin-bottom: 0;">
      This notification was automatically sent by CertDax.
    </p>
  </div>
</div>`;

export default function EmailTemplates() {
  const [loading, setLoading] = useState(true);
  const [templates, setTemplates] = useState<EmailTemplate[]>([]);
  const [expandedKey, setExpandedKey] = useState<string | null>(null);
  const [editSubject, setEditSubject] = useState('');
  const [editBody, setEditBody] = useState('');
  const [editRecipientsMode, setEditRecipientsMode] = useState<RecipientsMode>('group');
  const [editRecipientUserIds, setEditRecipientUserIds] = useState<number[]>([]);
  const [users, setUsers] = useState<UserOption[]>([]);
  const [saving, setSaving] = useState(false);
  const [resetting, setResetting] = useState<string | null>(null);
  const [success, setSuccess] = useState('');
  const [error, setError] = useState('');
  const [previewKey, setPreviewKey] = useState<string | null>(null);
  const [timezone, setTimezone] = useState('UTC');

  useEffect(() => {
    loadTemplates();
    api.get('/settings/app').then(({ data }) => {
      if (data.timezone) setTimezone(data.timezone);
    }).catch(() => {});
    api.get('/users').then(({ data }) => {
      if (Array.isArray(data)) setUsers(data);
    }).catch(() => {});
  }, []);

  const loadTemplates = async () => {
    try {
      const { data } = await api.get('/settings/email-templates');
      setTemplates(data);
    } catch {
      setError('Failed to load email templates');
    } finally {
      setLoading(false);
    }
  };

  const handleExpand = (key: string) => {
    if (expandedKey === key) {
      setExpandedKey(null);
      return;
    }
    const tpl = templates.find((t) => t.key === key);
    if (tpl) {
      setEditSubject(tpl.subject);
      setEditBody(tpl.body_html);
      setEditRecipientsMode(tpl.recipients_mode || 'group');
      setEditRecipientUserIds(tpl.recipient_user_ids || []);
    }
    setExpandedKey(key);
    setPreviewKey(null);
  };

  const handleSave = async (key: string) => {
    setError('');
    setSuccess('');
    setSaving(true);
    try {
      await api.put(`/settings/email-templates/${key}`, {
        subject: editSubject,
        body_html: editBody,
        recipients_mode: editRecipientsMode,
        recipient_user_ids:
          editRecipientsMode === 'personal' ? editRecipientUserIds : [],
      });
      await loadTemplates();
      setSuccess(`Template "${TEMPLATE_LABELS[key] || key}" saved`);
    } catch {
      setError('Failed to save template');
    } finally {
      setSaving(false);
    }
  };

  const handleReset = async (key: string) => {
    setError('');
    setSuccess('');
    setResetting(key);
    try {
      await api.delete(`/settings/email-templates/${key}`);
      const { data } = await api.get(`/settings/email-templates/${key}`);
      // Update local state with the default values
      setTemplates((prev) =>
        prev.map((t) => (t.key === key ? data : t))
      );
      if (expandedKey === key) {
        setEditSubject(data.subject);
        setEditBody(data.body_html);
        setEditRecipientsMode(data.recipients_mode || 'group');
        setEditRecipientUserIds(data.recipient_user_ids || []);
      }
      setSuccess(`Template "${TEMPLATE_LABELS[key] || key}" reset to default`);
    } catch {
      setError('Failed to reset template');
    } finally {
      setResetting(null);
    }
  };

  const toggleRecipientUser = (userId: number) => {
    setEditRecipientUserIds((prev) =>
      prev.includes(userId)
        ? prev.filter((id) => id !== userId)
        : [...prev, userId]
    );
  };

  // Map timezone to a matching locale and 12h/24h preference
  const formatInfoForTimezone = (tz: string): { locale: string; hour12: boolean } => {
    const map: Record<string, { locale: string; hour12: boolean }> = {
      'Europe/London': { locale: 'en-GB', hour12: true },
      'Europe/Dublin': { locale: 'en-IE', hour12: true },
      'Europe/Amsterdam': { locale: 'nl-NL', hour12: false },
      'Europe/Berlin': { locale: 'de-DE', hour12: false },
      'Europe/Vienna': { locale: 'de-AT', hour12: false },
      'Europe/Zurich': { locale: 'de-CH', hour12: false },
      'Europe/Paris': { locale: 'fr-FR', hour12: false },
      'Europe/Brussels': { locale: 'fr-BE', hour12: false },
      'Europe/Madrid': { locale: 'es-ES', hour12: false },
      'Europe/Rome': { locale: 'it-IT', hour12: false },
      'Europe/Lisbon': { locale: 'pt-PT', hour12: false },
      'Europe/Stockholm': { locale: 'sv-SE', hour12: false },
      'Europe/Oslo': { locale: 'nb-NO', hour12: false },
      'Europe/Copenhagen': { locale: 'da-DK', hour12: false },
      'Europe/Helsinki': { locale: 'fi-FI', hour12: false },
      'Europe/Warsaw': { locale: 'pl-PL', hour12: false },
      'Europe/Prague': { locale: 'cs-CZ', hour12: false },
      'Europe/Budapest': { locale: 'hu-HU', hour12: false },
      'Europe/Bucharest': { locale: 'ro-RO', hour12: false },
      'Europe/Athens': { locale: 'el-GR', hour12: false },
      'Europe/Istanbul': { locale: 'tr-TR', hour12: false },
      'Europe/Moscow': { locale: 'ru-RU', hour12: false },
      'Europe/Kiev': { locale: 'uk-UA', hour12: false },
      'Europe/Kyiv': { locale: 'uk-UA', hour12: false },
      'Asia/Tokyo': { locale: 'ja-JP', hour12: false },
      'Asia/Seoul': { locale: 'ko-KR', hour12: true },
      'Asia/Shanghai': { locale: 'zh-CN', hour12: false },
      'Asia/Hong_Kong': { locale: 'zh-HK', hour12: true },
      'Asia/Taipei': { locale: 'zh-TW', hour12: true },
      'Asia/Singapore': { locale: 'en-SG', hour12: true },
      'Asia/Kolkata': { locale: 'en-IN', hour12: true },
      'Asia/Calcutta': { locale: 'en-IN', hour12: true },
      'Asia/Dubai': { locale: 'ar-AE', hour12: true },
      'Asia/Riyadh': { locale: 'ar-SA', hour12: true },
      'Asia/Bangkok': { locale: 'th-TH', hour12: false },
      'Asia/Jakarta': { locale: 'id-ID', hour12: false },
      'Asia/Kuala_Lumpur': { locale: 'ms-MY', hour12: true },
      'Australia/Sydney': { locale: 'en-AU', hour12: true },
      'Australia/Melbourne': { locale: 'en-AU', hour12: true },
      'Australia/Perth': { locale: 'en-AU', hour12: true },
      'Australia/Brisbane': { locale: 'en-AU', hour12: true },
      'Pacific/Auckland': { locale: 'en-NZ', hour12: true },
      'America/Sao_Paulo': { locale: 'pt-BR', hour12: false },
      'America/Argentina/Buenos_Aires': { locale: 'es-AR', hour12: false },
      'America/Mexico_City': { locale: 'es-MX', hour12: true },
      'America/Bogota': { locale: 'es-CO', hour12: true },
      'America/Santiago': { locale: 'es-CL', hour12: false },
      'Africa/Johannesburg': { locale: 'en-ZA', hour12: false },
      'Africa/Cairo': { locale: 'ar-EG', hour12: true },
      'Africa/Lagos': { locale: 'en-NG', hour12: true },
      'Africa/Nairobi': { locale: 'en-KE', hour12: false },
    };
    if (map[tz]) return map[tz];
    // Region-based fallback
    if (tz.startsWith('America/')) return { locale: 'en-US', hour12: true };
    if (tz.startsWith('Europe/')) return { locale: 'en-GB', hour12: false };
    if (tz.startsWith('Asia/')) return { locale: 'en-GB', hour12: false };
    if (tz.startsWith('Australia/') || tz.startsWith('Pacific/')) return { locale: 'en-AU', hour12: true };
    if (tz.startsWith('Africa/')) return { locale: 'en-GB', hour12: false };
    return { locale: 'en-GB', hour12: false };
  };

  const renderPreview = (body: string) => {
    // Format sample dates using the configured timezone and matching locale
    const now = new Date();
    const { locale, hour12 } = formatInfoForTimezone(timezone);
    const dtFmt = new Intl.DateTimeFormat(locale, {
      year: 'numeric', month: 'short', day: '2-digit',
      hour: '2-digit', minute: '2-digit',
      timeZone: timezone,
      hour12,
    });
    const dateFmt = new Intl.DateTimeFormat(locale, {
      year: 'numeric', month: 'short', day: '2-digit',
      timeZone: timezone,
    });
    const formattedDt = dtFmt.format(now);
    const formattedExpiry = dateFmt.format(new Date(now.getTime() + 365 * 24 * 60 * 60 * 1000));

    const examples: Record<string, string> = {
      username: 'John Doe',
      reset_url: 'https://example.com/reset',
      release_url: 'https://example.com/releases',
      common_name: 'example.com',
      operator_name: 'certdax-operator',
      operator_version: '1.0.0',
      current_version: '2.0.0',
      latest_version: '2.0.0',
      requested_by: 'John Doe',
      requested_at: formattedDt,
      expires_at: formattedExpiry,
      issued_by: 'John Doe',
      issued_at: formattedDt,
      renewed_by: 'John Doe',
      renewed_at: formattedDt,
      created_by: 'John Doe',
      created_at: formattedDt,
      deleted_by: 'John Doe',
      deleted_at: formattedDt,
      validity_days: '365',
      error_message: 'DNS validation failed',
    };

    // First pass: replace {{variable}} inside HTML attribute values with plain text,
    // so we don't inject a <span> element into an attribute like href="..."
    let replaced = body.replace(
      /(=\s*"[^"]*)\{\{(\s*\w+\s*)\}\}([^"]*")/g,
      (_match, before: string, varName: string, after: string) =>
        `${before}${examples[varName.trim()] ?? varName.trim()}${after}`
    );

    // Second pass: wrap remaining {{variable}} occurrences with a highlight span
    replaced = replaced.replace(
      /\{\{(\s*\w+\s*)\}\}/g,
      (_match, varName: string) => {
        const name = varName.trim();
        return `<span style="background: #fef3c7; padding: 1px 4px; border-radius: 2px;">${examples[name] ?? name}</span>`;
      }
    );
    return replaced;
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-emerald-500" />
      </div>
    );
  }

  return (
    <div>
      <div className="mb-8">
        <Link
          to="/settings"
          className="mb-3 inline-flex items-center gap-1.5 text-sm text-slate-500 hover:text-slate-700 transition-colors"
        >
          <ArrowLeft className="w-4 h-4" />
          Back to settings
        </Link>
        <h1 className="text-2xl font-bold text-slate-900 flex items-center gap-3">
          <Mail className="w-7 h-7 text-slate-500" />
          Email Templates
        </h1>
        <p className="text-slate-500 mt-1">
          Customize email notification templates. Changes override the default templates.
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

      {/* Info box about base wrapper */}
      <div className="mb-6 bg-blue-50 border border-blue-200 rounded-lg p-4">
        <div className="flex items-start gap-3">
          <Info className="w-5 h-5 text-blue-500 mt-0.5 flex-shrink-0" />
          <div>
            <p className="text-sm font-medium text-blue-900">Template structure</p>
            <p className="text-sm text-blue-700 mt-1">
              Each template body is wrapped in a base layout with the CertDax header and footer.
              You only edit the inner content. Use <code className="bg-blue-100 px-1 py-0.5 rounded text-xs">{'{{variable_name}}'}</code> to
              insert dynamic values.
            </p>
          </div>
        </div>
      </div>

      <div className="space-y-3">
        {templates.map((tpl) => (
          <div
            key={tpl.key}
            className="bg-white rounded-xl shadow-sm border border-slate-200 overflow-hidden"
          >
            {/* Header */}
            <button
              onClick={() => handleExpand(tpl.key)}
              className="w-full flex items-center justify-between px-6 py-4 hover:bg-slate-50 transition-colors text-left"
            >
              <div className="flex items-center gap-3">
                {expandedKey === tpl.key ? (
                  <ChevronDown className="w-5 h-5 text-slate-400" />
                ) : (
                  <ChevronRight className="w-5 h-5 text-slate-400" />
                )}
                <div>
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-semibold text-slate-900">
                      {TEMPLATE_LABELS[tpl.key] || tpl.key}
                    </span>
                    {tpl.is_custom && (
                      <span className="text-xs bg-amber-100 text-amber-700 px-2 py-0.5 rounded-full font-medium">
                        Customized
                      </span>
                    )}
                  </div>
                  <p className="text-xs text-slate-500 mt-0.5">
                    {TEMPLATE_DESCRIPTIONS[tpl.key] || ''}
                  </p>
                </div>
              </div>
              <div className="flex items-center gap-2">
                {tpl.variables.length > 0 && (
                  <div className="hidden md:flex items-center gap-1 flex-wrap">
                    {tpl.variables.slice(0, 3).map((v) => (
                      <span
                        key={v}
                        className="text-xs bg-slate-100 text-slate-500 px-1.5 py-0.5 rounded font-mono"
                      >
                        {v}
                      </span>
                    ))}
                    {tpl.variables.length > 3 && (
                      <span className="text-xs text-slate-400">
                        +{tpl.variables.length - 3}
                      </span>
                    )}
                  </div>
                )}
              </div>
            </button>

            {/* Expanded editor */}
            {expandedKey === tpl.key && (
              <div className="border-t border-slate-200 px-6 py-5 space-y-4">
                {/* Recipients */}
                <div className="bg-slate-50 rounded-lg p-3">
                  <div className="flex items-center gap-2 mb-2">
                    <Users className="w-4 h-4 text-slate-500" />
                    <p className="text-xs font-semibold text-slate-600">Recipients</p>
                  </div>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                    {(['admins', 'group', 'everyone', 'personal'] as RecipientsMode[]).map((mode) => (
                      <label
                        key={mode}
                        className={`flex items-start gap-2 px-3 py-2 rounded-lg border text-sm cursor-pointer transition-colors ${
                          editRecipientsMode === mode
                            ? 'border-emerald-400 bg-white'
                            : 'border-slate-200 bg-white hover:border-slate-300'
                        }`}
                      >
                        <input
                          type="radio"
                          name={`recipients-mode-${tpl.key}`}
                          value={mode}
                          checked={editRecipientsMode === mode}
                          onChange={() => setEditRecipientsMode(mode)}
                          className="mt-0.5 accent-emerald-500"
                        />
                        <span>
                          <span className="block font-medium text-slate-700">
                            {RECIPIENT_MODE_LABELS[mode]}
                          </span>
                          <span className="block text-xs text-slate-500 mt-0.5">
                            {RECIPIENT_MODE_DESCRIPTIONS[mode]}
                          </span>
                        </span>
                      </label>
                    ))}
                  </div>

                  {editRecipientsMode === 'personal' && (
                    <div className="mt-3">
                      <p className="text-xs font-semibold text-slate-600 mb-1.5">
                        Selected users ({editRecipientUserIds.length})
                      </p>
                      <div className="bg-white border border-slate-200 rounded-lg max-h-48 overflow-y-auto divide-y divide-slate-100">
                        {users.length === 0 && (
                          <div className="px-3 py-2 text-xs text-slate-500">
                            No users available.
                          </div>
                        )}
                        {users.map((u) => (
                          <label
                            key={u.id}
                            className="flex items-center gap-2 px-3 py-2 text-sm cursor-pointer hover:bg-slate-50"
                          >
                            <input
                              type="checkbox"
                              checked={editRecipientUserIds.includes(u.id)}
                              onChange={() => toggleRecipientUser(u.id)}
                              className="accent-emerald-500"
                            />
                            <span className="flex-1 min-w-0">
                              <span className="block text-slate-700 truncate">
                                {u.display_name || u.email}
                              </span>
                              <span className="block text-xs text-slate-500 truncate">
                                {u.email}
                                {u.is_admin && (
                                  <span className="ml-2 inline-block text-[10px] uppercase tracking-wide bg-slate-100 text-slate-600 px-1.5 py-0.5 rounded">
                                    admin
                                  </span>
                                )}
                              </span>
                            </span>
                          </label>
                        ))}
                      </div>
                    </div>
                  )}
                </div>

                {/* Variables reference */}
                {tpl.variables.length > 0 && (
                  <div className="bg-slate-50 rounded-lg p-3">
                    <p className="text-xs font-semibold text-slate-600 mb-2">
                      Available variables:
                    </p>
                    <div className="flex flex-wrap gap-1.5">
                      {tpl.variables.map((v) => (
                        <span key={v} className="relative group">
                          <code
                            className="text-xs bg-white border border-slate-200 text-slate-700 px-2 py-1 rounded font-mono cursor-pointer hover:bg-emerald-50 hover:border-emerald-300 hover:text-emerald-700 transition-colors"
                            onClick={() => navigator.clipboard.writeText(`{{${v}}}`)}
                          >
                            {`{{${v}}}`}
                          </code>
                          {VARIABLE_DESCRIPTIONS[v] && (
                            <span className="pointer-events-none absolute bottom-full left-0 mb-2 z-20 w-56 rounded-lg bg-slate-800 px-3 py-2 text-xs text-white opacity-0 group-hover:opacity-100 transition-opacity shadow-lg">
                              <span className="block font-mono text-emerald-300 mb-1">{`{{${v}}}`}</span>
                              {VARIABLE_DESCRIPTIONS[v]}
                              <span className="absolute top-full left-4 border-4 border-transparent border-t-slate-800" />
                            </span>
                          )}
                        </span>
                      ))}
                    </div>
                  </div>
                )}

                {/* Subject */}
                <div>
                  <label className="block text-sm font-medium text-slate-700 mb-1">
                    Subject
                  </label>
                  <input
                    type="text"
                    value={editSubject}
                    onChange={(e) => setEditSubject(e.target.value)}
                    className="w-full px-4 py-2.5 border border-slate-300 rounded-lg focus:ring-2 focus:ring-emerald-500 focus:border-emerald-500 outline-none text-sm font-mono"
                  />
                </div>

                {/* Body editor / preview toggle */}
                <div>
                  <div className="flex items-center justify-between mb-1">
                    <label className="block text-sm font-medium text-slate-700">
                      Body (HTML)
                    </label>
                    <div className="flex items-center gap-1 bg-slate-100 rounded-lg p-0.5">
                      <button
                        type="button"
                        onClick={() => setPreviewKey(null)}
                        className={`flex items-center gap-1 px-3 py-1 rounded-md text-xs font-medium transition-colors ${
                          previewKey !== tpl.key
                            ? 'bg-white text-slate-700 shadow-sm'
                            : 'text-slate-500 hover:text-slate-700'
                        }`}
                      >
                        <Code className="w-3 h-3" />
                        Code
                      </button>
                      <button
                        type="button"
                        onClick={() => setPreviewKey(tpl.key)}
                        className={`flex items-center gap-1 px-3 py-1 rounded-md text-xs font-medium transition-colors ${
                          previewKey === tpl.key
                            ? 'bg-white text-slate-700 shadow-sm'
                            : 'text-slate-500 hover:text-slate-700'
                        }`}
                      >
                        <Eye className="w-3 h-3" />
                        Preview
                      </button>
                    </div>
                  </div>

                  {previewKey === tpl.key ? (
                    <div className="email-preview border border-slate-300 rounded-lg p-4 bg-white min-h-[200px]">
                      <div
                        dangerouslySetInnerHTML={{
                          __html: renderPreview(editBody),
                        }}
                      />
                    </div>
                  ) : (
                    <textarea
                      value={editBody}
                      onChange={(e) => setEditBody(e.target.value)}
                      rows={12}
                      className="w-full px-4 py-3 border border-slate-300 rounded-lg focus:ring-2 focus:ring-emerald-500 focus:border-emerald-500 outline-none text-sm font-mono leading-relaxed"
                      spellCheck={false}
                    />
                  )}
                </div>

                {/* Actions */}
                <div className="flex items-center justify-between pt-2">
                  <button
                    type="button"
                    onClick={() => handleReset(tpl.key)}
                    disabled={!tpl.is_custom || resetting === tpl.key}
                    className="flex items-center gap-2 px-4 py-2 border border-slate-300 text-slate-700 rounded-lg hover:bg-slate-50 transition-colors text-sm font-medium disabled:opacity-50 disabled:cursor-not-allowed"
                  >
                    {resetting === tpl.key ? (
                      <Loader2 className="w-4 h-4 animate-spin" />
                    ) : (
                      <RotateCcw className="w-4 h-4" />
                    )}
                    Reset to default
                  </button>
                  <button
                    type="button"
                    onClick={() => handleSave(tpl.key)}
                    disabled={saving}
                    className="flex items-center gap-2 bg-emerald-500 hover:bg-emerald-600 disabled:bg-emerald-300 text-white px-6 py-2 rounded-lg text-sm font-medium transition-colors"
                  >
                    {saving ? (
                      <Loader2 className="w-4 h-4 animate-spin" />
                    ) : (
                      <Save className="w-4 h-4" />
                    )}
                    Save template
                  </button>
                </div>
              </div>
            )}
          </div>
        ))}
      </div>

      {/* Base wrapper reference (collapsible) */}
      <details className="mt-8 bg-white rounded-xl shadow-sm border border-slate-200 overflow-hidden">
        <summary className="px-6 py-4 cursor-pointer hover:bg-slate-50 transition-colors text-sm font-semibold text-slate-700 flex items-center gap-2">
          <Code className="w-4 h-4" />
          Base wrapper template (read-only reference)
        </summary>
        <div className="border-t border-slate-200 px-6 py-4">
          <pre className="text-xs font-mono text-slate-600 bg-slate-50 p-4 rounded-lg overflow-x-auto whitespace-pre-wrap">
            {BASE_WRAPPER}
          </pre>
        </div>
      </details>
    </div>
  );
}
