import { useState } from 'react';
import { useNavigate } from 'react-router-dom';

import logoPale from '../assets/brand/logo-pale.png';
import { ErrorBanner } from '../components/ui';
import { useAuth } from '../auth/AuthContext';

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
    body: 'Students choose whether to share their name.',
    icon: (
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden="true">
        <path d="M12 3.6 5.2 6.3v5.4c0 4 2.9 7.4 6.8 8.7 3.9-1.3 6.8-4.7 6.8-8.7V6.3Z" strokeLinejoin="round" />
        <path d="m9.3 12.1 2 2 3.5-3.7" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
    ),
  },
  {
    title: 'Every concern in one place',
    body: 'Filters, statuses and assignment for the whole caseload.',
    icon: (
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden="true">
        <rect x="4" y="4.4" width="16" height="15.2" rx="3" />
        <path d="M8 9h8M8 12.6h8M8 16.2h4.6" strokeLinecap="round" />
      </svg>
    ),
  },
  {
    title: 'Accountable by design',
    body: 'Views and changes are recorded in the audit log.',
    icon: (
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden="true">
        <path d="M12 3.8 4.8 6.9v5c0 4.4 3 7.8 7.2 9.1 4.2-1.3 7.2-4.7 7.2-9.1v-5Z" strokeLinejoin="round" />
        <path d="M12 8.8v3.4l2.2 1.6" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
    ),
  },
];

export default function LoginPage() {
  const navigate = useNavigate();
  const { login } = useAuth();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const onSubmit = async (event) => {
    event.preventDefault();
    setError('');
    setBusy(true);
    const result = await login(username, password);
    setBusy(false);
    if (result.ok) navigate('/', { replace: true });
    else setError(result.error);
  };

  return (
    <div className="login-shell">
      <section className="login-art">
        <div className="login-brand">
          <img src={logoPale} alt="" />
          <div>
            <strong>iCare</strong>
            <span>You Share, I Care</span>
          </div>
        </div>

        <div className="login-pitch">
          <h2>A safer way to speak up.</h2>
          <p>
            iCare brings student concerns to the people who can act on them — with anonymity
            intact and every step on record.
          </p>

          <ul className="login-points">
            {HIGHLIGHTS.map((item) => (
              <li key={item.title}>
                <span className="login-point-icon" aria-hidden="true">
                  {item.icon}
                </span>
                <span>
                  <strong>{item.title}</strong>
                  {item.body}
                </span>
              </li>
            ))}
          </ul>
        </div>

        <p className="login-art-foot">Guidance Office · iCare concern reporting</p>
      </section>

      <section className="login-form">
        <form className="login-card" onSubmit={onSubmit}>
          <div className="login-mini-brand">
            <img src={logoPale} alt="" />
            <strong>iCare</strong>
          </div>

          <span className="login-eyebrow">Staff portal</span>
          <h1>Welcome back</h1>
          <p className="sub">Sign in with your school-issued staff account to review student concerns.</p>

          <ErrorBanner message={error} />

          <div className="field">
            <label htmlFor="username">Username</label>
            <div className="login-input">
              <UserIcon />
              <input
                id="username"
                value={username}
                onChange={(event) => setUsername(event.target.value)}
                autoComplete="username"
                placeholder="e.g. personnel"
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
              >
                {showPassword ? 'Hide' : 'Show'}
              </button>
            </div>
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

          <div className="login-demo">
            <strong>Demo accounts</strong>
            <div className="row">
              <span>Administrator</span>
              <code>admin · iCareAdmin@2026</code>
            </div>
            <div className="row">
              <span>School personnel</span>
              <code>personnel · Staff@2026</code>
            </div>
          </div>

          <p className="login-foot">Students sign in from the iCare mobile app.</p>
        </form>
      </section>
    </div>
  );
}
