import { useEffect, useState, useRef } from 'react';
import { Camera, Save, User as UserIcon, ShieldCheck, ShieldOff, KeyRound, Bell, Mail, ChevronDown, Fingerprint, Trash2, Plus, Users, Globe } from 'lucide-react';
import { startRegistration } from '@simplewebauthn/browser';
import api from '../services/api';
import { subscribeToPush, unsubscribeFromPush } from '../services/push';
import type { User } from '../types';

interface TotpStatus {
  enabled: boolean;
  required_by_policy: boolean;
  oidc_managed?: boolean;
}

interface TotpSetupData {
  secret: string;
  otpauth_uri: string;
  qr_code_png_base64: string;
}

interface Passkey {
  id: number;
  name: string | null;
  created_at: string;
  last_used_at: string | null;
}

// WebAuthn/passkeys require a secure context (HTTPS or localhost). Over plain
// HTTP the browser exposes neither `PublicKeyCredential` nor an authenticator,
// so we hide the registration UI entirely instead of letting it fail.
const PASSKEYS_SUPPORTED =
  typeof window !== 'undefined' &&
  window.isSecureContext &&
  typeof window.PublicKeyCredential !== 'undefined';

export default function Profile() {
  const [user, setUser] = useState<User | null>(null);
  const [email, setEmail] = useState('');
  const [displayName, setDisplayName] = useState('');
  const [bio, setBio] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [profileImage, setProfileImage] = useState<string | null>(null);
  const [gravatarBusy, setGravatarBusy] = useState(false);
  const [notifyEmail, setNotifyEmail] = useState(true);
  const [notifyBrowser, setNotifyBrowser] = useState(true);
  const [notifyExpanded, setNotifyExpanded] = useState(false);
  const [testingPush, setTestingPush] = useState(false);
  const [saving, setSaving] = useState(false);
  const [success, setSuccess] = useState('');
  const [error, setError] = useState('');
  const fileInputRef = useRef<HTMLInputElement>(null);

  // TOTP state
  const [totpStatus, setTotpStatus] = useState<TotpStatus | null>(null);
  const [totpSetup, setTotpSetup] = useState<TotpSetupData | null>(null);
  const [totpCode, setTotpCode] = useState('');
  const [totpBusy, setTotpBusy] = useState(false);
  const [totpError, setTotpError] = useState('');
  const [totpSuccess, setTotpSuccess] = useState('');
  const [showDisable, setShowDisable] = useState(false);

  // Passkey state
  const [passkeys, setPasskeys] = useState<Passkey[]>([]);
  const [passkeyBusy, setPasskeyBusy] = useState(false);
  const [passkeyError, setPasskeyError] = useState('');
  const [passkeySuccess, setPasskeySuccess] = useState('');
  const [newPasskeyName, setNewPasskeyName] = useState('');

  const loadTotpStatus = () => {
    api.get<TotpStatus>('/auth/totp/status')
      .then(({ data }) => setTotpStatus(data))
      .catch(() => setTotpStatus(null));
  };

  const loadPasskeys = () => {
    api.get<Passkey[]>('/auth/webauthn/credentials')
      .then(({ data }) => setPasskeys(data))
      .catch(() => setPasskeys([]));
  };

  useEffect(() => {
    api.get('/auth/me').then(({ data }) => {
      setUser(data);
      setEmail(data.email);
      setDisplayName(data.display_name || '');
      setBio(data.bio || '');
      setProfileImage(data.profile_image);
      setNotifyEmail(data.notify_email !== false);
      const choice = localStorage.getItem('certdax-notif-prompt-choice');
      const perm = 'Notification' in window ? window.Notification.permission : 'denied';
      const localAllowed = choice === 'allowed' && perm === 'granted';
      setNotifyBrowser((data.notify_browser !== false) && localAllowed);
    });
    loadTotpStatus();
    loadPasskeys();
  }, []);

  const startTotpEnrol = async () => {
    setTotpError('');
    setTotpSuccess('');
    setTotpBusy(true);
    try {
      const { data } = await api.post<TotpSetupData>('/auth/totp/enroll');
      setTotpSetup(data);
      setTotpCode('');
    } catch (err: unknown) {
      const axiosErr = err as { response?: { data?: { detail?: string } } };
      setTotpError(axiosErr.response?.data?.detail || 'Could not start TOTP setup');
    } finally {
      setTotpBusy(false);
    }
  };

  const confirmTotpEnrol = async (e: React.FormEvent) => {
    e.preventDefault();
    setTotpError('');
    setTotpBusy(true);
    try {
      await api.post('/auth/totp/enroll/confirm', { code: totpCode });
      setTotpSetup(null);
      setTotpCode('');
      setTotpSuccess('Two-factor authentication is now active on your account.');
      loadTotpStatus();
    } catch (err: unknown) {
      const axiosErr = err as { response?: { data?: { detail?: string } } };
      setTotpError(axiosErr.response?.data?.detail || 'Invalid verification code');
    } finally {
      setTotpBusy(false);
    }
  };

  const cancelTotpEnrol = () => {
    setTotpSetup(null);
    setTotpCode('');
    setTotpError('');
  };

  const registerPasskey = async () => {
    setPasskeyError('');
    setPasskeySuccess('');
    setPasskeyBusy(true);
    try {
      const { data: opt } = await api.post('/auth/webauthn/register/options', {});
      const attestation = await startRegistration({ optionsJSON: opt.options });
      await api.post('/auth/webauthn/register/verify', {
        credential: attestation,
        state: opt.state,
        name: newPasskeyName.trim() || null,
      });
      setNewPasskeyName('');
      setPasskeySuccess('Passkey registered successfully.');
      loadPasskeys();
    } catch (err: unknown) {
      if (err && typeof err === 'object' && 'name' in err && (err as { name: string }).name === 'NotAllowedError') {
        setPasskeyError('Passkey registration was cancelled.');
      } else if (err && typeof err === 'object' && 'response' in err) {
        const axiosErr = err as { response?: { data?: { detail?: string } } };
        setPasskeyError(axiosErr.response?.data?.detail || 'Could not register passkey');
      } else {
        setPasskeyError('Could not register passkey');
      }
    } finally {
      setPasskeyBusy(false);
    }
  };

  const deletePasskey = async (id: number) => {
    setPasskeyError('');
    setPasskeySuccess('');
    try {
      await api.delete(`/auth/webauthn/credentials/${id}`);
      setPasskeySuccess('Passkey removed.');
      loadPasskeys();
    } catch (err: unknown) {
      const axiosErr = err as { response?: { data?: { detail?: string } } };
      setPasskeyError(axiosErr.response?.data?.detail || 'Could not remove passkey');
    }
  };

  const submitDisable = async (e: React.FormEvent) => {
    e.preventDefault();
    setTotpError('');
    setTotpBusy(true);
    try {
      await api.post('/auth/totp/disable', { code: totpCode });
      setShowDisable(false);
      setTotpCode('');
      setTotpSuccess('Two-factor authentication has been disabled.');
      loadTotpStatus();
    } catch (err: unknown) {
      const axiosErr = err as { response?: { data?: { detail?: string } } };
      setTotpError(axiosErr.response?.data?.detail || 'Could not disable TOTP');
    } finally {
      setTotpBusy(false);
    }
  };

  const handleImageUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    if (file.size > 2_000_000) {
      setError('Profile picture is too large (max 2MB)');
      return;
    }

    if (!file.type.startsWith('image/')) {
      setError('Only images are allowed');
      return;
    }

    const reader = new FileReader();
    reader.onload = () => {
      setProfileImage(reader.result as string);
      setError('');
    };
    reader.readAsDataURL(file);
  };

  const useGravatar = async () => {
    setError('');
    setSuccess('');
    if (!email.trim()) {
      setError('Enter an email address first to load a Gravatar.');
      return;
    }
    setGravatarBusy(true);
    try {
      const normalized = email.trim().toLowerCase();
      const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(normalized));
      const hash = Array.from(new Uint8Array(digest))
        .map((b) => b.toString(16).padStart(2, '0'))
        .join('');
      // Probe with d=404 so we can tell whether a Gravatar actually exists.
      await new Promise<void>((resolve, reject) => {
        const img = new Image();
        img.onload = () => resolve();
        img.onerror = () => reject(new Error('not found'));
        img.src = `https://www.gravatar.com/avatar/${hash}?s=200&d=404`;
      });
      setProfileImage(`https://www.gravatar.com/avatar/${hash}?s=200`);
      setSuccess('Gravatar loaded. Click “Save changes” to apply it.');
    } catch {
      setError('No Gravatar was found for this email address.');
    } finally {
      setGravatarBusy(false);
    }
  };
  const handleToggleBrowser = async (enabled: boolean) => {
    if (!('Notification' in window)) {
      setNotifyBrowser(enabled);
      return;
    }
    if (enabled) {
      try {
        const result = await window.Notification.requestPermission();
        if (result === 'granted') {
          localStorage.setItem('certdax-notif-prompt-choice', 'allowed');
          setNotifyBrowser(true);
          subscribeToPush();
        } else {
          localStorage.setItem('certdax-notif-prompt-choice', 'dismissed');
          setNotifyBrowser(false);
          setError('Browser notifications were blocked. Allow them in your browser site settings to enable in-app notifications.');
        }
      } catch {
        setNotifyBrowser(false);
      }
    } else {
      localStorage.setItem('certdax-notif-prompt-choice', 'dismissed');
      setNotifyBrowser(false);
      unsubscribeFromPush();
      if (window.Notification.permission === 'granted') {
        setSuccess('In-app notifications disabled. To fully revoke the browser permission, remove it from your browser site settings.');
      }
    }
  };

  const handleTestNotification = async () => {
    setError('');
    setSuccess('');
    setTestingPush(true);
    try {
      if ('Notification' in window && window.Notification.permission !== 'granted') {
        const result = await window.Notification.requestPermission();
        if (result !== 'granted') {
          setError('Allow browser notifications first, then send a test again.');
          return;
        }
      }
      // Make sure this browser has a fresh subscription registered server-side
      // before asking the server to push to it.
      await subscribeToPush();
      const { data } = await api.post('/notifications/push/test');
      if (data.sent > 0) {
        setSuccess(`Test notification sent to ${data.sent} device(s). It should appear within a few seconds.`);
      } else if (!data.subscriptions) {
        setError('No push subscription is registered for this browser yet. Allow notifications (and install the PWA on mobile), then try again.');
      } else {
        setError('A subscription exists but delivery failed. Check the backend logs and that VAPID/Web Push is configured.');
      }
    } catch {
      setError('Could not send the test notification.');
    } finally {
      setTestingPush(false);
    }
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setSuccess('');

    if (password && password !== confirmPassword) {
      setError('Passwords do not match');
      return;
    }

    setSaving(true);
    try {
      const body: Record<string, string | boolean | null> = {};
      if (displayName !== (user?.display_name || '')) body.display_name = displayName || null;
      if (bio !== (user?.bio || '')) body.bio = bio || null;
      if (email !== user?.email) body.email = email;
      if (password) body.password = password;
      if (profileImage !== user?.profile_image) body.profile_image = profileImage;
      if (notifyEmail !== (user?.notify_email !== false)) body.notify_email = notifyEmail;
      if (notifyBrowser !== (user?.notify_browser !== false)) body.notify_browser = notifyBrowser;

      if (Object.keys(body).length === 0) {
        setSuccess('No changes to save');
        setSaving(false);
        return;
      }

      const { data } = await api.put('/auth/me', body);
      setUser(data);
      setProfileImage(data.profile_image);
      setBio(data.bio || '');
      setPassword('');
      setConfirmPassword('');
      setSuccess('Profile updated successfully');
      window.dispatchEvent(new CustomEvent('profile-updated', { detail: data }));
    } catch (err: unknown) {
      if (err && typeof err === 'object' && 'response' in err) {
        const axiosErr = err as { response?: { data?: { detail?: string } } };
        setError(axiosErr.response?.data?.detail || 'An error occurred');
      } else {
        setError('An error occurred');
      }
    } finally {
      setSaving(false);
    }
  };

  if (!user) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-emerald-500" />
      </div>
    );
  }

  return (
    <div className="max-w-6xl mx-auto space-y-8">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Profile settings</h1>
        <p className="text-slate-500 mt-1">Manage your account and profile picture</p>
      </div>

      {error && (
        <div className="bg-red-50 text-red-700 px-4 py-3 rounded-lg text-sm">{error}</div>
      )}
      {success && (
        <div className="bg-emerald-50 text-emerald-700 px-4 py-3 rounded-lg text-sm">{success}</div>
      )}

      <form onSubmit={handleSave} className="space-y-6">
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Profile picture */}
        <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-6 lg:row-start-1 lg:col-start-1">
          <h2 className="text-lg font-semibold text-slate-900 mb-4">Profile picture</h2>
          <div className="flex flex-col sm:flex-row items-center gap-6">
            <div className="relative">
              {profileImage ? (
                <img
                  src={profileImage}
                  alt={user.username}
                  className="w-24 h-24 rounded-full object-cover border-4 border-slate-100"
                />
              ) : (
                <div className="w-24 h-24 bg-emerald-500 rounded-full flex items-center justify-center border-4 border-slate-100">
                  <span className="text-3xl font-bold text-white">
                    {user.username.charAt(0).toUpperCase()}
                  </span>
                </div>
              )}
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                className="absolute bottom-0 right-0 w-8 h-8 bg-slate-900 rounded-full flex items-center justify-center hover:bg-slate-700 transition-colors"
              >
                <Camera className="w-4 h-4 text-white" />
              </button>
              <input
                ref={fileInputRef}
                type="file"
                accept="image/*"
                onChange={handleImageUpload}
                className="hidden"
              />
            </div>
            <div>
              <p className="text-sm font-medium text-slate-900">{user.username}</p>
              <p className="text-xs text-slate-400 mt-1">
                JPG, PNG or GIF. Max 2MB.
              </p>
              <div className="flex items-center gap-3 mt-2">
                <button
                  type="button"
                  onClick={useGravatar}
                  disabled={gravatarBusy}
                  className="inline-flex items-center gap-1.5 text-xs font-medium text-emerald-600 hover:text-emerald-700 disabled:opacity-50"
                >
                  <Globe className="w-3.5 h-3.5" />
                  {gravatarBusy ? 'Loading…' : 'Use Gravatar'}
                </button>
                {profileImage && (
                  <button
                    type="button"
                    onClick={() => setProfileImage(null)}
                    className="text-xs text-red-500 hover:text-red-700"
                  >
                    Remove photo
                  </button>
                )}
              </div>
            </div>
          </div>

          {user.group_name && (
            <div className="flex items-center gap-2 mt-5 px-3 py-2 bg-slate-50 border border-slate-200 rounded-lg">
              <Users className="w-4 h-4 text-slate-400 shrink-0" />
              <span className="text-sm text-slate-600">
                Group: <span className="font-medium text-slate-800">{user.group_name}</span>
              </span>
            </div>
          )}

          <div className="mt-5">
            <label className="block text-sm font-medium text-slate-700 mb-1">
              About me
            </label>
            <p className="text-xs text-slate-500 mb-2">
              Only visible to administrators. Use it to note your role, team, or how to reach you for
              account and certificate matters.
            </p>
            <textarea
              value={bio}
              onChange={(e) => setBio(e.target.value)}
              rows={4}
              maxLength={1000}
              placeholder="Visible to administrators — add your role, team, or how to reach you for account or certificate matters…"
              className="w-full px-4 py-2.5 border border-slate-300 rounded-lg focus:ring-2 focus:ring-emerald-500 focus:border-emerald-500 outline-none resize-none text-sm"
            />
            <p className="text-xs text-slate-400 mt-1 text-right">{bio.length}/1000</p>
          </div>
        </div>

        {/* Account info */}
        <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-6 lg:row-start-2 lg:col-start-1 lg:row-span-2">
          <h2 className="text-lg font-semibold text-slate-900 mb-4">Account details</h2>
          <div className="space-y-4">
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">
                Username
              </label>
              <div className="flex items-center gap-2 px-4 py-2.5 bg-slate-50 border border-slate-200 rounded-lg">
                <UserIcon className="w-4 h-4 text-slate-400" />
                <span className="text-sm text-slate-600">{user.username}</span>
              </div>
              <p className="text-xs text-slate-400 mt-1">
                Username cannot be changed
              </p>
            </div>

            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">
                Display name
              </label>
              <input
                type="text"
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                placeholder="How do you want to be displayed?"
                autoComplete="off"
                className="w-full px-4 py-2.5 border border-slate-300 rounded-lg focus:ring-2 focus:ring-emerald-500 focus:border-emerald-500 outline-none"
              />
              <p className="text-xs text-slate-400 mt-1">
                Shown instead of your username
              </p>
            </div>

            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">
                Email
              </label>
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                // Opt out of password-manager autofill. ``autocomplete="off"``
                // is widely ignored on email fields, so we also set the
                // vendor-specific ignore hints for 1Password, LastPass and
                // Bitwarden.
                autoComplete="off"
                data-1p-ignore="true"
                data-lpignore="true"
                data-form-type="other"
                className="w-full px-4 py-2.5 border border-slate-300 rounded-lg focus:ring-2 focus:ring-emerald-500 focus:border-emerald-500 outline-none"
              />
            </div>
          </div>
        </div>

        {/* Two-factor authentication */}
        <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-6 lg:row-start-1 lg:col-start-2">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-lg font-semibold text-slate-900">Two-factor authentication</h2>
            {user.oidc_managed ? (
              <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-blue-50 text-blue-700 text-xs font-medium">
                <Globe className="w-3.5 h-3.5" />
                Managed by SSO
              </span>
            ) : totpStatus?.enabled ? (
              <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-emerald-50 text-emerald-700 text-xs font-medium">
                <ShieldCheck className="w-3.5 h-3.5" />
                Active
              </span>
            ) : (
              <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-slate-100 text-slate-600 text-xs font-medium">
                <ShieldOff className="w-3.5 h-3.5" />
                Not configured
              </span>
            )}
          </div>

          {user.oidc_managed ? (
            <p className="text-sm text-slate-600 bg-slate-50 border border-slate-200 rounded-lg px-4 py-3">
              Your account signs in through an external identity provider. Two-factor
              authentication and passkeys are managed there — set up your second factor
              with your identity provider. CertDax does not add a separate one for SSO
              accounts.
            </p>
          ) : (
          <>
          {totpError && (
            <div className="bg-red-50 text-red-700 px-4 py-3 rounded-lg text-sm mb-4">
              {totpError}
            </div>
          )}
          {totpSuccess && (
            <div className="bg-emerald-50 text-emerald-700 px-4 py-3 rounded-lg text-sm mb-4">
              {totpSuccess}
            </div>
          )}

          {totpStatus?.enabled ? (
            <div className="space-y-3">
              <p className="text-sm text-slate-600">
                Your account is protected by an authenticator app. You'll be asked for a 6-digit code at every login.
              </p>
              {totpStatus.required_by_policy ? (
                <p className="text-xs text-slate-500 bg-slate-50 border border-slate-200 rounded-lg px-3 py-2">
                  Two-factor authentication is required by the system policy and cannot be disabled.
                  Contact an administrator if you need to reset it.
                </p>
              ) : showDisable ? (
                <form
                  onSubmit={submitDisable}
                  className="space-y-3 p-4 bg-slate-50 rounded-lg border border-slate-200"
                >
                  <p className="text-sm text-slate-600">
                    Enter the current 6-digit code from your authenticator app to confirm:
                  </p>
                  <input
                    type="text"
                    inputMode="numeric"
                    pattern="\d{6}"
                    maxLength={6}
                    autoFocus
                    value={totpCode}
                    onChange={(e) => setTotpCode(e.target.value.replace(/\D/g, ''))}
                    placeholder="123456"
                    className="w-full px-4 py-2.5 text-center text-xl tracking-widest font-mono border border-slate-300 rounded-lg focus:ring-2 focus:ring-red-500 focus:border-red-500 outline-none"
                    required
                  />
                  <div className="flex gap-2">
                    <button
                      type="submit"
                      disabled={totpBusy}
                      className="flex-1 bg-red-500 hover:bg-red-600 disabled:bg-red-300 text-white px-4 py-2 rounded-lg text-sm font-medium transition-colors"
                    >
                      {totpBusy ? 'Disabling…' : 'Confirm and disable'}
                    </button>
                    <button
                      type="button"
                      onClick={() => { setShowDisable(false); setTotpCode(''); setTotpError(''); }}
                      className="px-4 py-2 rounded-lg text-sm font-medium border border-slate-300 text-slate-700 hover:bg-slate-100 transition-colors"
                    >
                      Cancel
                    </button>
                  </div>
                </form>
              ) : (
                <button
                  type="button"
                  onClick={() => { setShowDisable(true); setTotpError(''); setTotpSuccess(''); }}
                  className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium border border-red-200 text-red-700 hover:bg-red-50 transition-colors"
                >
                  <ShieldOff className="w-4 h-4" />
                  Disable two-factor authentication
                </button>
              )}
            </div>
          ) : totpStatus?.required_by_policy ? (
            <div className="space-y-3">
              <p className="text-sm text-slate-600">
                Two-factor authentication is required by the system policy.
              </p>
              <p className="text-xs text-slate-500 bg-amber-50 border border-amber-200 rounded-lg px-3 py-2">
                You will be guided through the setup wizard automatically the next time you sign in.
              </p>
            </div>
          ) : totpSetup ? (
            <div className="space-y-4">
              <p className="text-sm text-slate-600">
                Scan this QR code with your authenticator app (Google Authenticator, 1Password, Authy, etc.):
              </p>
              <div className="flex justify-center bg-slate-50 rounded-lg p-4">
                <img src={totpSetup.qr_code_png_base64} alt="TOTP QR code" className="w-44 h-44" />
              </div>
              <div className="text-xs text-slate-500 text-center">
                Or enter this secret manually:
                <div className="mt-1 font-mono text-sm text-slate-700 break-all bg-slate-50 px-3 py-2 rounded">
                  {totpSetup.secret}
                </div>
              </div>

              <form onSubmit={confirmTotpEnrol} className="space-y-3 pt-2">
                <label className="block text-sm font-medium text-slate-700">
                  Enter the 6-digit code shown in your app
                </label>
                <input
                  type="text"
                  inputMode="numeric"
                  pattern="\d{6}"
                  maxLength={6}
                  autoFocus
                  value={totpCode}
                  onChange={(e) => setTotpCode(e.target.value.replace(/\D/g, ''))}
                  placeholder="123456"
                  className="w-full px-4 py-2.5 text-center text-xl tracking-widest font-mono border border-slate-300 rounded-lg focus:ring-2 focus:ring-emerald-500 focus:border-emerald-500 outline-none"
                  required
                />
                <div className="flex gap-2">
                  <button
                    type="submit"
                    disabled={totpBusy}
                    className="flex-1 bg-emerald-500 hover:bg-emerald-600 disabled:bg-emerald-300 text-white px-4 py-2 rounded-lg text-sm font-medium transition-colors"
                  >
                    {totpBusy ? 'Activating…' : 'Activate'}
                  </button>
                  <button
                    type="button"
                    onClick={cancelTotpEnrol}
                    className="px-4 py-2 rounded-lg text-sm font-medium border border-slate-300 text-slate-700 hover:bg-slate-100 transition-colors"
                  >
                    Cancel
                  </button>
                </div>
              </form>
            </div>
          ) : (
            <div className="space-y-3">
              <p className="text-sm text-slate-600">
                Add an extra layer of security by linking an authenticator app. You'll be prompted for a 6-digit code at every login.
              </p>
              <button
                type="button"
                onClick={startTotpEnrol}
                disabled={totpBusy}
                className="inline-flex items-center gap-2 bg-emerald-500 hover:bg-emerald-600 disabled:bg-emerald-300 text-white px-4 py-2 rounded-lg text-sm font-medium transition-colors"
              >
                <KeyRound className="w-4 h-4" />
                {totpBusy ? 'Loading…' : 'Set up two-factor authentication'}
              </button>
            </div>
          )}

          {/* Passkeys */}
          <div className="mt-6 pt-6 border-t border-slate-200">
            <div className="flex items-center justify-between mb-3">
              <div className="flex items-center gap-2">
                <Fingerprint className="w-5 h-5 text-emerald-600" />
                <h3 className="text-base font-semibold text-slate-900">Passkeys</h3>
              </div>
              {passkeys.length > 0 && (
                <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-emerald-50 text-emerald-700 text-xs font-medium">
                  {passkeys.length} active
                </span>
              )}
            </div>

            <p className="text-sm text-slate-600 mb-3">
              Register a passkey (Touch ID, Windows Hello, security key, or your phone) to sign in
              without typing a code. A passkey replaces the authenticator code as your second step;
              two-factor authentication stays required.
            </p>

            {!PASSKEYS_SUPPORTED ? (
              <p className="text-xs text-amber-700 bg-amber-50 border border-amber-200 rounded-lg px-3 py-2 mb-3">
                Passkeys require a secure connection. Open CertDax over HTTPS (or via
                localhost) to register and use passkeys.
              </p>
            ) : !totpStatus?.enabled && (
              <p className="text-xs text-slate-500 bg-amber-50 border border-amber-200 rounded-lg px-3 py-2 mb-3">
                Set up an authenticator app first. Passkeys are an alternative to the code at login,
                but two-factor authentication must be enabled.
              </p>
            )}

            {passkeyError && (
              <div className="bg-red-50 text-red-700 px-4 py-3 rounded-lg text-sm mb-3">
                {passkeyError}
              </div>
            )}
            {passkeySuccess && (
              <div className="bg-emerald-50 text-emerald-700 px-4 py-3 rounded-lg text-sm mb-3">
                {passkeySuccess}
              </div>
            )}

            {passkeys.length > 0 && (
              <ul className="space-y-2 mb-4">
                {passkeys.map((pk) => (
                  <li
                    key={pk.id}
                    className="flex items-center justify-between gap-3 px-3 py-2.5 bg-slate-50 border border-slate-200 rounded-lg"
                  >
                    <div className="min-w-0">
                      <div className="text-sm font-medium text-slate-800 truncate">
                        {pk.name || 'Unnamed passkey'}
                      </div>
                      <div className="text-xs text-slate-500">
                        Added {new Date(pk.created_at).toLocaleDateString()}
                        {pk.last_used_at && ` · Last used ${new Date(pk.last_used_at).toLocaleDateString()}`}
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={() => deletePasskey(pk.id)}
                      className="shrink-0 p-2 rounded-lg text-red-600 hover:bg-red-50 transition-colors"
                      title="Remove passkey"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </li>
                ))}
              </ul>
            )}

            {totpStatus?.enabled && PASSKEYS_SUPPORTED && (
              <div className="flex flex-col sm:flex-row gap-2">
                <input
                  type="text"
                  value={newPasskeyName}
                  onChange={(e) => setNewPasskeyName(e.target.value)}
                  placeholder="Passkey name (optional, e.g. MacBook)"
                  maxLength={100}
                  // Opt out of autofill so password managers don't try to
                  // inject a one-time/verification code into this plain
                  // label field.
                  name="passkey-label"
                  autoComplete="off"
                  data-1p-ignore="true"
                  data-lpignore="true"
                  data-form-type="other"
                  className="flex-1 px-4 py-2 border border-slate-300 rounded-lg text-sm focus:ring-2 focus:ring-emerald-500 focus:border-emerald-500 outline-none"
                />
                <button
                  type="button"
                  onClick={registerPasskey}
                  disabled={passkeyBusy}
                  className="inline-flex items-center justify-center gap-2 bg-slate-800 hover:bg-slate-900 disabled:bg-slate-400 text-white px-4 py-2 rounded-lg text-sm font-medium transition-colors"
                >
                  <Plus className="w-4 h-4" />
                  {passkeyBusy ? 'Waiting…' : 'Add passkey'}
                </button>
              </div>
            )}
          </div>
          </>
          )}
        </div>

        {/* Password change */}
        <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-6 lg:row-start-2 lg:col-start-2">
          <h2 className="text-lg font-semibold text-slate-900 mb-4">Change password</h2>
          <div className="space-y-4">
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">
                New password
              </label>
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                autoComplete="new-password"
                className="w-full px-4 py-2.5 border border-slate-300 rounded-lg focus:ring-2 focus:ring-emerald-500 focus:border-emerald-500 outline-none"
                placeholder="Leave empty to keep unchanged"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">
                Confirm password
              </label>
              <input
                type="password"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                autoComplete="new-password"
                className="w-full px-4 py-2.5 border border-slate-300 rounded-lg focus:ring-2 focus:ring-emerald-500 focus:border-emerald-500 outline-none"
                placeholder="Repeat new password"
              />
            </div>
          </div>
        </div>

        {/* Notification preferences */}
        <div className="bg-white rounded-xl shadow-sm border border-slate-200 lg:row-start-3 lg:col-start-2">
          <button
            type="button"
            onClick={() => setNotifyExpanded((v) => !v)}
            className="w-full flex items-center justify-between gap-3 p-6 text-left"
            aria-expanded={notifyExpanded}
          >
            <div className="flex items-center gap-3">
              <Bell className="w-5 h-5 text-slate-500" />
              <div>
                <h2 className="text-lg font-semibold text-slate-900">Notification preferences</h2>
                <p className="text-xs text-slate-500 mt-0.5">
                  Email: <span className="font-medium text-slate-700">{notifyEmail ? 'on' : 'off'}</span>
                  <span className="mx-2 text-slate-300">·</span>
                  In-app: <span className="font-medium text-slate-700">{notifyBrowser ? 'on' : 'off'}</span>
                </p>
              </div>
            </div>
            <ChevronDown
              className={`w-5 h-5 text-slate-400 shrink-0 transition-transform ${notifyExpanded ? 'rotate-180' : ''}`}
            />
          </button>
          {notifyExpanded && (
            <div className="px-6 pb-6 space-y-3">
              <label className="flex items-start justify-between gap-4 p-3 rounded-lg border border-slate-200 hover:bg-slate-50 cursor-pointer transition-colors">
                <div className="flex items-start gap-3">
                  <Mail className="w-5 h-5 text-slate-500 mt-0.5 shrink-0" />
                  <div>
                    <div className="text-sm font-medium text-slate-900">Email notifications</div>
                    <div className="text-xs text-slate-500 mt-0.5">
                      Receive emails about certificate events, deployments and other system activity.
                    </div>
                  </div>
                </div>
                <div className="relative inline-flex shrink-0">
                  <input
                    type="checkbox"
                    className="sr-only peer"
                    checked={notifyEmail}
                    onChange={(e) => setNotifyEmail(e.target.checked)}
                  />
                  <div className="w-11 h-6 bg-slate-200 peer-checked:bg-emerald-500 rounded-full transition-colors after:content-[''] after:absolute after:top-0.5 after:left-0.5 after:bg-white after:rounded-full after:h-5 after:w-5 after:transition-transform peer-checked:after:translate-x-5" />
                </div>
              </label>
              <label className="flex items-start justify-between gap-4 p-3 rounded-lg border border-slate-200 hover:bg-slate-50 cursor-pointer transition-colors">
                <div className="flex items-start gap-3">
                  <Bell className="w-5 h-5 text-slate-500 mt-0.5 shrink-0" />
                  <div>
                    <div className="text-sm font-medium text-slate-900">In-app notifications</div>
                    <div className="text-xs text-slate-500 mt-0.5">
                      Show the notification bell badge and feed inside CertDax.
                    </div>
                  </div>
                </div>
                <div className="relative inline-flex shrink-0">
                  <input
                    type="checkbox"
                    className="sr-only peer"
                    checked={notifyBrowser}
                    onChange={(e) => handleToggleBrowser(e.target.checked)}
                  />
                  <div className="w-11 h-6 bg-slate-200 peer-checked:bg-emerald-500 rounded-full transition-colors after:content-[''] after:absolute after:top-0.5 after:left-0.5 after:bg-white after:rounded-full after:h-5 after:w-5 after:transition-transform peer-checked:after:translate-x-5" />
                </div>
              </label>

              <div className="flex items-center justify-between gap-3 pt-1">
                <p className="text-xs text-slate-500">
                  Not sure if push works on this device? Send yourself a test.
                </p>
                <button
                  type="button"
                  onClick={handleTestNotification}
                  disabled={testingPush}
                  className="flex items-center gap-2 border border-slate-300 hover:bg-slate-50 disabled:opacity-50 text-slate-700 px-3 py-1.5 rounded-lg text-xs font-medium transition-colors shrink-0"
                >
                  <Bell className="w-3.5 h-3.5" />
                  {testingPush ? 'Sending…' : 'Send test notification'}
                </button>
              </div>
            </div>
          )}
        </div>
        </div>

        <div className="flex justify-end">
          <button
            type="submit"
            disabled={saving}
            className="flex items-center gap-2 bg-emerald-500 hover:bg-emerald-600 disabled:bg-emerald-300 text-white px-6 py-2.5 rounded-lg text-sm font-medium transition-colors"
          >
            <Save className="w-4 h-4" />
            {saving ? 'Saving...' : 'Save changes'}
          </button>
        </div>
      </form>
    </div>
  );
}
