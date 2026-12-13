import { useEffect, useState } from 'react';
import { Navigate, useNavigate } from 'react-router-dom';

import { api } from '../api/client';
import AuthFrame from '../components/AuthFrame';
import Icon from '../components/Icon';
import { ErrorBanner } from '../components/ui';
import { useAuth } from '../auth/AuthContext';
import { useDocumentTitle } from '../lib/useDocumentTitle';

function UserIcon() {
  return (
    <svg className="lead" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" aria-hidden="true">
      <circle cx="12" cy="8" r="3.4" />
      <path d="M5 20c.7-3.4 3.6-5.4 7-5.4s6.3 2 7 5.4" strokeLinecap="round" />
    </svg>
  );
}

function LockIcon() {
  return (
    <svg className="lead" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" aria-hidden="true">
      <rect x="4.8" y="10.2" width="14.4" height="9.4" rx="2.6" />
      <path d="M8.4 10.2V8a3.6 3.6 0 0 1 7.2 0v2.2" strokeLinecap="round" />
    </svg>
  );
}

const HIGHLIGHTS = [
  {
    title: 'Anonymous or confidential',
    body: 'Students choose whether to share their name — anonymity is absolute.',
    icon: (
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden="true">
        <path d="M12 3.6 5.2 6.3v5.4c0 4 2.9 7.4 6.8 8.7 3.9-1.3 6.8-4.7 6.8-8.7V6.3Z" strokeLinejoin="round" />
        <path d="m9.3 12.1 2 2 3.5-3.7" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
    ),
  },
  {
    title: 'Every concern in one place',
    body: 'Each report is routed to the office that can act on it.',
    icon: (
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden="true">
        <rect x="4" y="4.4" width="16" height="15.2" rx="3" />
        <path d="M8 9h8M8 12.6h8M8 16.2h4.6" strokeLinecap="round" />
      </svg>
    ),
  },
  {
    title: 'Accountable by design',
    body: 'Coordination between offices and every decision are on record.',
    icon: (
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden="true">
        <path d="M12 3.8 4.8 6.9v5c0 4.4 3 7.8 7.2 9.1 4.2-1.3 7.2-4.7 7.2-9.1v-5Z" strokeLinejoin="round" />
        <path d="M12 8.8v3.4l2.2 1.6" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
    ),
  },
];

export default function LoginPage() {
  useDocumentTitle('Sign in');
  const navigate = useNavigate();
  const { login, logout, user } = useAuth();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [remember, setRemember] = useState(true);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const passwordChanged = new URLSearchParams(window.location.search).get('changed') === '1';
  // The list is served by the backend and only exists in demo mode, so a real
  // deployment never renders these credentials even if the bundle is public.
  const showDemo = !import.meta.env.PROD;
  const [demo, setDemo] = useState(null);

  useEffect(() => {
    if (!showDemo) return undefined;
    let mounted = true;
    (async () => {
      const result = await api('/api/auth/demo-accounts/');
      if (mounted && result.ok) setDemo(result.data);
    })();
    return () => {
      mounted = false;
    };
  }, [showDemo]);

  const onSubmit = async (event) => {
    event.preventDefault();
    if (busy) return;
    setError('');
    setBusy(true);
    const result = await login(username, password, remember);
    setBusy(false);

    if (!result.ok) {
      setError(result.error);
      return;
    }

    // Student accounts are valid iCare logins, but they belong in the mobile
    // app — this portal is for staff and administrators only.
    if (result.user?.role === 'student') {
      await logout();
      setPassword('');
      setError(
        'This portal is for staff and administrators. Students sign in from the iCare mobile app.',
      );
      return;
    }

    navigate('/', { replace: true });
  };

  // Staff already signed in have no business on this screen.
  if (user && user.role !== 'student') return <Navigate to="/" replace />;

  return (
    <AuthFrame
      title="Welcome Back!"
      subtitle="Please enter your login details below."
      highlights={HIGHLIGHTS}
      pitch={{
        title: 'A safer way to speak up.',
        body: 'iCare brings student concerns to the people who can act on them — with anonymity intact and every step on record.',
      }}
      onSubmit={onSubmit}
      footer={
        <>
          <p className="login-legal">
            Authorized staff only. Account credentials are issued by the school administrator.
          </p>
        </>
      }
    >

          {passwordChanged ? (
            <div className="success-banner">Password changed. Sign in with your new password.</div>
          ) : null}
          <ErrorBanner message={error} />

          <div className="field">
            <label htmlFor="username">Account ID</label>
            <div className="login-input">
              <UserIcon />
              <input
                id="username"
                value={username}
                onChange={(event) => setUsername(event.target.value)}
                autoComplete="username"
                placeholder="Enter your account id"
                required
              />
            </div>
          </div>

          <div className="field">
            <label htmlFor="password">Password</label>
            <div className="login-input has-toggle">
              <LockIcon />
              <input
                id="password"
                type={showPassword ? 'text' : 'password'}
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                autoComplete="current-password"
                placeholder="Enter your password"
                required
              />
              <button
                className="login-toggle"
                type="button"
                onClick={() => setShowPassword((value) => !value)}
                aria-label={showPassword ? 'Hide password' : 'Show password'}
                title={showPassword ? 'Hide password' : 'Show password'}
              >
                <Icon name={showPassword ? 'eye-off' : 'eye'} size={18} />
              </button>
            </div>
          </div>

          <div className="login-row">
            <label className="login-check">
              <input
                type="checkbox"
                checked={remember}
                onChange={(event) => setRemember(event.target.checked)}
              />
              <span>Remember me</span>
            </label>
            <button
              type="button"
              className="login-link"
              onClick={() => navigate('/forgot-password')}
            >
              Forgot password?
            </button>
          </div>

          <button className="btn login-submit" type="submit" disabled={busy}>
            {busy ? (
              <>
                <span className="login-spinner" aria-hidden="true" />
                Signing in…
              </>
            ) : (
              'Log in'
            )}
          </button>

          {showDemo && demo ? (
            <details className="login-demo">
              <summary>
                <span>Demo accounts</span>
                <em>Show web sign-ins</em>
              </summary>
              <div className="demo-body">
                <div className="demo-office">
                  <span className="demo-office-name">Administrator</span>
                  <div className="demo-row">
                    <span>
                      {demo.admin.position}
                      <em>{demo.admin.department_name}</em>
                    </span>
                    <code>
                      {demo.admin.username} · {demo.admin.password}
                    </code>
                  </div>
                </div>
                {demo.departments.map((group) => (
                  <div className="demo-office" key={group.code}>
                    <span className="demo-office-name">{group.label}</span>
                    {group.accounts.map((account) => (
                      <div className="demo-row" key={account.username}>
                        <span>
                          {account.role_label}
                          <em>{account.position}</em>
                        </span>
                        <code>
                          {account.username} · {account.password}
                        </code>
                      </div>
                    ))}
                  </div>
                ))}
                <p className="demo-warning">{demo.notice}</p>
              </div>
            </details>
          ) : null}

    </AuthFrame>
  );
}
