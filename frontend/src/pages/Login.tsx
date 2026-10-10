import { useEffect, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { Lock, LogIn, ShieldCheck, KeyRound, Fingerprint } from 'lucide-react';
import { startAuthentication } from '@simplewebauthn/browser';
import api from '../services/api';
import { scheduleSessionExpiry } from '../services/session';
import { takeRedirect } from '../services/postLoginRedirect';

type TotpStage = 'none' | 'verify' | 'setup';

// WebAuthn/passkeys only work in a secure context (HTTPS or localhost). Hide
// the passkey options entirely when CertDax is served over plain HTTP.
const PASSKEYS_SUPPORTED =
  typeof window !== 'undefined' &&
  window.isSecureContext &&
  typeof window.PublicKeyCredential !== 'undefined';

interface TotpSetupData {
  secret: string;
  otpauth_uri: string;
  qr_code_png_base64: string;
}

export default function Login() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const [checkingSetup, setCheckingSetup] = useState(true);
  const [backendStarting, setBackendStarting] = useState(false);
  const [isRegister, setIsRegister] = useState(false);
  const [needsSetup, setNeedsSetup] = useState(false);
  const [showForgot, setShowForgot] = useState(false);
  const [forgotEmail, setForgotEmail] = useState('');
  const [forgotMessage, setForgotMessage] = useState('');
  const [forgotLoading, setForgotLoading] = useState(false);
  const [username, setUsername] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [oidcConfig, setOidcConfig] = useState<{ enabled: boolean; display_name: string; provider_name: string } | null>(null);

  // TOTP / 2FA state
  const [totpStage, setTotpStage] = useState<TotpStage>('none');
  const [interimToken, setInterimToken] = useState('');
  const [totpCode, setTotpCode] = useState('');
  const [totpError, setTotpError] = useState('');
  const [totpLoading, setTotpLoading] = useState(false);
  const [setupData, setSetupData] = useState<TotpSetupData | null>(null);
  const [passkeyAvailable, setPasskeyAvailable] = useState(false);
  const [passkeyLoading, setPasskeyLoading] = useState(false);
  const [passwordlessBusy, setPasswordlessBusy] = useState(false);

  useEffect(() => {
    // Handle OIDC callback token
    const token = searchParams.get('token');
    if (token) {
      localStorage.setItem('token', token);
      scheduleSessionExpiry();
      navigate(takeRedirect() || '/', { replace: true });
      return;
    }

    let attempt = 0;
    const checkSetup = () => {
      api.get('/setup/status').then(({ data }) => {
        if (data.needs_setup) {
          navigate('/setup', { replace: true });
          return;
        }
        setNeedsSetup(false);
        setCheckingSetup(false);
      }).catch(() => {
        attempt++;
        if (attempt >= 2) setBackendStarting(true);
        setTimeout(checkSetup, 2000);
      });
    };
    checkSetup();

    api.get('/oidc/config').then(({ data }) => {
      if (data?.enabled) setOidcConfig(data);
    }).catch(() => {});
  }, [searchParams, navigate]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setLoading(true);

    try {
      const endpoint = isRegister ? '/auth/register' : '/auth/login';
      const body = isRegister
        ? { username, email, password }
        : { username, password };

      const { data } = await api.post(endpoint, body);

      if (data.totp_required) {
        setInterimToken(data.access_token);
        setPasskeyAvailable(!!data.passkey_available);
        setTotpStage('verify');
        return;
      }
      if (data.totp_setup_required) {
        setInterimToken(data.access_token);
        setTotpStage('setup');
        try {
          const { data: setup } = await api.post(
            '/auth/totp/setup',
            {},
            { headers: { Authorization: `Bearer ${data.access_token}` } },
          );
          setSetupData(setup);
        } catch {
          setTotpError('Failed to start TOTP setup. Please try again.');
        }
        return;
      }

      localStorage.setItem('token', data.access_token);
      scheduleSessionExpiry();
      navigate(takeRedirect() || '/');
    } catch (err: unknown) {
      if (err && typeof err === 'object' && 'response' in err) {
        const axiosErr = err as { response?: { data?: { detail?: string } } };
        setError(axiosErr.response?.data?.detail || 'An error occurred');
      } else {
        setError('An error occurred');
      }
    } finally {
      setLoading(false);
    }
  };

  const submitTotpCode = async (mode: 'verify' | 'enable') => {
    setTotpError('');
    if (!/^\d{6}$/.test(totpCode.trim())) {
      setTotpError('Enter the 6-digit code from your authenticator app.');
      return;
    }
    setTotpLoading(true);
    try {
      const path = mode === 'verify' ? '/auth/totp/verify' : '/auth/totp/enable';
      const { data } = await api.post(
        path,
        { code: totpCode.trim() },
        { headers: { Authorization: `Bearer ${interimToken}` } },
      );
      localStorage.setItem('token', data.access_token);
      scheduleSessionExpiry();
      navigate(takeRedirect() || '/');
    } catch (err: unknown) {
      if (err && typeof err === 'object' && 'response' in err) {
        const axiosErr = err as { response?: { data?: { detail?: string } } };
        setTotpError(axiosErr.response?.data?.detail || 'Invalid code');
      } else {
        setTotpError('Invalid code');
      }
    } finally {
      setTotpLoading(false);
    }
  };

  const loginWithPasskey = async () => {
    setTotpError('');
    setPasskeyLoading(true);
    try {
      const auth = { headers: { Authorization: `Bearer ${interimToken}` } };
      const { data: opt } = await api.post('/auth/webauthn/login/options', {}, auth);
      const assertion = await startAuthentication({ optionsJSON: opt.options });
      const { data } = await api.post(
        '/auth/webauthn/login/verify',
        { credential: assertion, state: opt.state },
        auth,
      );
      localStorage.setItem('token', data.access_token);
      scheduleSessionExpiry();
      navigate(takeRedirect() || '/');
    } catch (err: unknown) {
      if (err && typeof err === 'object' && 'name' in err && (err as { name: string }).name === 'NotAllowedError') {
        setTotpError('Passkey sign-in was cancelled.');
      } else if (err && typeof err === 'object' && 'response' in err) {
        const axiosErr = err as { response?: { data?: { detail?: string } } };
        setTotpError(axiosErr.response?.data?.detail || 'Passkey sign-in failed');
      } else {
        setTotpError('Passkey sign-in failed');
      }
    } finally {
      setPasskeyLoading(false);
    }
  };

  const signInWithPasskey = async () => {
    setError('');
    setPasswordlessBusy(true);
    try {
      const { data: opt } = await api.post('/auth/webauthn/login/begin', {});
      const assertion = await startAuthentication({ optionsJSON: opt.options });
      const { data } = await api.post(
        '/auth/webauthn/login/complete',
        { credential: assertion, state: opt.state },
      );
      localStorage.setItem('token', data.access_token);
      scheduleSessionExpiry();
      navigate(takeRedirect() || '/');
    } catch (err: unknown) {
      if (err && typeof err === 'object' && 'name' in err && (err as { name: string }).name === 'NotAllowedError') {
        setError('Passkey sign-in was cancelled or no passkey was available.');
      } else if (err && typeof err === 'object' && 'response' in err) {
        const axiosErr = err as { response?: { data?: { detail?: string } } };
        setError(axiosErr.response?.data?.detail || 'Passkey sign-in failed');
      } else {
        setError('Passkey sign-in failed');
      }
    } finally {
      setPasswordlessBusy(false);
    }
  };

  const cancelTotp = () => {
    setTotpStage('none');
    setInterimToken('');
    setTotpCode('');
    setTotpError('');
    setSetupData(null);
    setPasskeyAvailable(false);
  };

  const handleForgotPassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setForgotLoading(true);
    setForgotMessage('');
    try {
      const { data } = await api.post('/auth/forgot-password', { email: forgotEmail });
      setForgotMessage(data.detail);
    } catch {
      setForgotMessage('An error occurred. Please try again later.');
    } finally {
      setForgotLoading(false);
    }
  };

  if (checkingSetup) {
    if (backendStarting) {
      return (
        <div className="min-h-screen bg-slate-900 flex items-center justify-center p-4">
          <div className="text-center">
            <div className="w-16 h-16 bg-emerald-500 rounded-2xl flex items-center justify-center mx-auto mb-6 animate-pulse">
              <Lock className="w-8 h-8 text-white" />
            </div>
            <h1 className="text-2xl font-bold text-white mb-2">CertDax</h1>
            <p className="text-slate-400">Starting up, please wait...</p>
            <div className="mt-6">
              <div className="animate-spin rounded-full h-6 w-6 border-b-2 border-emerald-500 mx-auto" />
            </div>
          </div>
        </div>
      );
    }
    return null;
  }

  return (
    <div className="min-h-screen bg-slate-900 flex items-center justify-center p-4">
      <div className="w-full max-w-md">
        <div className="text-center mb-8">
          <div className="w-16 h-16 bg-emerald-500 rounded-2xl flex items-center justify-center mx-auto mb-4">
            <Lock className="w-8 h-8 text-white" />
          </div>
          <h1 className="text-3xl font-bold text-white">CertDax</h1>
          <p className="text-slate-400 mt-2">SSL Certificate Dashboard</p>
        </div>

        <div className="bg-white rounded-2xl shadow-xl p-8">
          {totpStage === 'verify' ? (
            <>
              <div className="flex items-center gap-3 mb-6">
                <div className="w-10 h-10 shrink-0 bg-emerald-100 rounded-lg flex items-center justify-center">
                  <ShieldCheck className="w-5 h-5 text-emerald-600" />
                </div>
                <div>
                  <h2 className="text-xl font-semibold text-slate-900">Two-factor authentication</h2>
                  <p className="text-sm text-slate-500">Enter the 6-digit code from your authenticator app.</p>
                </div>
              </div>

              {totpError && (
                <div className="bg-red-50 text-red-700 px-4 py-3 rounded-lg text-sm mb-4">
                  {totpError}
                </div>
              )}

              <form
                onSubmit={(e) => { e.preventDefault(); submitTotpCode('verify'); }}
                className="space-y-4"
              >
                <input
                  type="text"
                  inputMode="numeric"
                  pattern="\d{6}"
                  maxLength={6}
                  autoFocus
                  value={totpCode}
                  onChange={(e) => setTotpCode(e.target.value.replace(/\D/g, ''))}
                  placeholder="123456"
                  className="w-full px-4 py-3 text-center text-2xl tracking-widest font-mono border border-slate-300 rounded-lg focus:ring-2 focus:ring-emerald-500 focus:border-emerald-500 outline-none"
                  required
                />
                <button
                  type="submit"
                  disabled={totpLoading}
                  className="w-full bg-emerald-500 text-white py-2.5 rounded-lg hover:bg-emerald-600 transition-colors font-medium disabled:opacity-50"
                >
                  {totpLoading ? 'Verifying…' : 'Verify and continue'}
                </button>
              </form>

              {passkeyAvailable && PASSKEYS_SUPPORTED && (
                <>
                  <div className="flex items-center gap-3 my-5">
                    <div className="h-px flex-1 bg-slate-200" />
                    <span className="text-xs text-slate-400 uppercase tracking-wide">or</span>
                    <div className="h-px flex-1 bg-slate-200" />
                  </div>
                  <button
                    type="button"
                    onClick={loginWithPasskey}
                    disabled={passkeyLoading}
                    className="w-full flex items-center justify-center gap-2 border border-slate-300 text-slate-700 py-2.5 rounded-lg hover:bg-slate-50 transition-colors font-medium disabled:opacity-50"
                  >
                    <Fingerprint className="w-5 h-5 text-emerald-600" />
                    {passkeyLoading ? 'Waiting for passkey…' : 'Use a passkey'}
                  </button>
                </>
              )}

              <div className="mt-6 text-center">
                <button
                  onClick={cancelTotp}
                  className="text-sm text-slate-500 hover:text-slate-700"
                >
                  Cancel and back to login
                </button>
              </div>
            </>
          ) : totpStage === 'setup' ? (
            <>
              <div className="flex items-center gap-3 mb-6">
                <div className="w-10 h-10 shrink-0 bg-emerald-100 rounded-lg flex items-center justify-center">
                  <KeyRound className="w-5 h-5 text-emerald-600" />
                </div>
                <div>
                  <h2 className="text-xl font-semibold text-slate-900">Set up two-factor authentication</h2>
                  <p className="text-sm text-slate-500">This account requires TOTP. Scan the QR code below to continue.</p>
                </div>
              </div>

              {totpError && (
                <div className="bg-red-50 text-red-700 px-4 py-3 rounded-lg text-sm mb-4">
                  {totpError}
                </div>
              )}

              {setupData ? (
                <div className="space-y-4">
                  <div className="flex justify-center bg-slate-50 rounded-lg p-4">
                    <img src={setupData.qr_code_png_base64} alt="TOTP QR code" className="w-48 h-48" />
                  </div>
                  <div className="text-xs text-slate-500 text-center">
                    Or enter this secret manually:
                    <div className="mt-1 font-mono text-sm text-slate-700 break-all bg-slate-50 px-3 py-2 rounded">
                      {setupData.secret}
                    </div>
                  </div>

                  <form
                    onSubmit={(e) => { e.preventDefault(); submitTotpCode('enable'); }}
                    className="space-y-4 pt-2"
                  >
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
                      className="w-full px-4 py-3 text-center text-2xl tracking-widest font-mono border border-slate-300 rounded-lg focus:ring-2 focus:ring-emerald-500 focus:border-emerald-500 outline-none"
                      required
                    />
                    <button
                      type="submit"
                      disabled={totpLoading}
                      className="w-full bg-emerald-500 text-white py-2.5 rounded-lg hover:bg-emerald-600 transition-colors font-medium disabled:opacity-50"
                    >
                      {totpLoading ? 'Activating…' : 'Activate and continue'}
                    </button>
                  </form>
                </div>
              ) : (
                <div className="flex justify-center py-8">
                  <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-emerald-500" />
                </div>
              )}

              <div className="mt-6 text-center">
                <button
                  onClick={cancelTotp}
                  className="text-sm text-slate-500 hover:text-slate-700"
                >
                  Cancel and back to login
                </button>
              </div>
            </>
          ) : showForgot ? (
            <>
              <h2 className="text-xl font-semibold text-slate-900 mb-6">
                Forgot password
              </h2>
              <p className="text-sm text-slate-500 mb-4">
                Enter your email address and we'll send you a link to reset your password.
              </p>

              {forgotMessage && (
                <div className="bg-emerald-50 text-emerald-700 px-4 py-3 rounded-lg text-sm mb-4">
                  {forgotMessage}
                </div>
              )}

              <form onSubmit={handleForgotPassword} className="space-y-4">
                <div>
                  <label className="block text-sm font-medium text-slate-700 mb-1">
                    Email address
                  </label>
                  <input
                    type="email"
                    value={forgotEmail}
                    onChange={(e) => setForgotEmail(e.target.value)}
                    className="w-full px-4 py-2.5 border border-slate-300 rounded-lg focus:ring-2 focus:ring-emerald-500 focus:border-emerald-500 outline-none"
                    required
                  />
                </div>

                <button
                  type="submit"
                  disabled={forgotLoading}
                  className="w-full bg-emerald-500 text-white py-2.5 rounded-lg hover:bg-emerald-600 transition-colors font-medium disabled:opacity-50"
                >
                  {forgotLoading ? 'Sending...' : 'Send reset link'}
                </button>
              </form>

              <div className="mt-6 text-center">
                <button
                  onClick={() => { setShowForgot(false); setForgotMessage(''); }}
                  className="text-sm text-emerald-600 hover:text-emerald-700 font-medium"
                >
                  Back to login
                </button>
              </div>
            </>
          ) : (
            <>
              <h2 className="text-xl font-semibold text-slate-900 mb-6">
                {isRegister ? 'Create account' : 'Login'}
              </h2>

              {error && (
                <div className="bg-red-50 text-red-700 px-4 py-3 rounded-lg text-sm mb-4">
                  {error}
                </div>
              )}

              <form onSubmit={handleSubmit} className="space-y-4">
                <div>
                  <label className="block text-sm font-medium text-slate-700 mb-1">
                    {isRegister ? 'Username' : 'Email or username'}
                  </label>
                  <input
                    type="text"
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                    className="w-full px-4 py-2.5 border border-slate-300 rounded-lg focus:ring-2 focus:ring-emerald-500 focus:border-emerald-500 outline-none"
                    required
                  />
                </div>

                {isRegister && (
                  <div>
                    <label className="block text-sm font-medium text-slate-700 mb-1">
                      Email
                    </label>
                    <input
                      type="email"
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      className="w-full px-4 py-2.5 border border-slate-300 rounded-lg focus:ring-2 focus:ring-emerald-500 focus:border-emerald-500 outline-none"
                      required
                    />
                  </div>
                )}

                <div>
                  <label className="block text-sm font-medium text-slate-700 mb-1">
                    Password
                  </label>
                  <input
                    type="password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className="w-full px-4 py-2.5 border border-slate-300 rounded-lg focus:ring-2 focus:ring-emerald-500 focus:border-emerald-500 outline-none"
                    required
                  />
                </div>

                <button
                  type="submit"
                  disabled={loading}
                  className="w-full bg-emerald-500 text-white py-2.5 rounded-lg hover:bg-emerald-600 transition-colors font-medium disabled:opacity-50"
                >
                  {loading
                    ? 'Loading...'
                    : isRegister
                    ? 'Create account'
                    : 'Login'}
                </button>
              </form>

              {!isRegister && PASSKEYS_SUPPORTED && (
                <div className="mt-4">
                  <div className="relative my-4">
                    <div className="absolute inset-0 flex items-center">
                      <div className="w-full border-t border-slate-200" />
                    </div>
                    <div className="relative flex justify-center text-xs uppercase">
                      <span className="bg-white px-2 text-slate-400">or</span>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={signInWithPasskey}
                    disabled={passwordlessBusy}
                    className="w-full flex items-center justify-center gap-2 border border-slate-300 text-slate-700 py-2.5 rounded-lg hover:bg-slate-50 transition-colors font-medium disabled:opacity-50"
                  >
                    <Fingerprint className="w-5 h-5 text-emerald-600" />
                    {passwordlessBusy ? 'Waiting for passkey…' : 'Sign in with a passkey'}
                  </button>
                </div>
              )}

              {oidcConfig && !isRegister && (
                <div className="mt-4">
                  <div className="relative my-4">
                    <div className="absolute inset-0 flex items-center">
                      <div className="w-full border-t border-slate-200" />
                    </div>
                    <div className="relative flex justify-center text-xs uppercase">
                      <span className="bg-white px-2 text-slate-400">or</span>
                    </div>
                  </div>
                  <a
                    href="/api/oidc/login"
                    className="w-full flex items-center justify-center gap-2 bg-slate-800 text-white py-2.5 rounded-lg hover:bg-slate-700 transition-colors font-medium"
                  >
                    <LogIn className="w-4 h-4" />
                    Login with {oidcConfig.display_name}
                  </a>
                </div>
              )}

              <div className="mt-6 text-center space-y-2">
                {!isRegister && (
                  <button
                    onClick={() => setShowForgot(true)}
                    className="text-sm text-slate-500 hover:text-slate-700 block w-full"
                  >
                    Forgot password?
                  </button>
                )}
                {needsSetup && (
                  <button
                    onClick={() => {
                      setIsRegister(!isRegister);
                      setError('');
                    }}
                    className="text-sm text-emerald-600 hover:text-emerald-700 font-medium"
                  >
                    {isRegister
                      ? 'Already have an account? Log in'
                      : 'First time? Create an admin account'}
                  </button>
                )}
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
