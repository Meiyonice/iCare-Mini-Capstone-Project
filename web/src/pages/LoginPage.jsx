import { useState } from 'react';
import { useNavigate } from 'react-router-dom';

import logoPurple from '../assets/brand/logo-purple.png';
import { ErrorBanner } from '../components/ui';
import { useAuth } from '../auth/AuthContext';

export default function LoginPage() {
  const navigate = useNavigate();
  const { login } = useAuth();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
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
      <div className="login-art">
        <img className="logo" src={logoPurple} alt="iCare" />
        <h1>iCare</h1>
        <p>You Share, I Care</p>
      </div>

      <div className="login-form">
        <form className="card" onSubmit={onSubmit}>
          <h2>Staff sign in</h2>
          <p className="sub">School personnel and administrators only.</p>

          <ErrorBanner message={error} />

          <div className="field" style={{ marginBottom: 12 }}>
            <label htmlFor="username">Username</label>
            <input
              id="username"
              className="input"
              value={username}
              onChange={(event) => setUsername(event.target.value)}
              autoComplete="username"
              required
            />
          </div>

          <div className="field" style={{ marginBottom: 18 }}>
            <label htmlFor="password">Password</label>
            <input
              id="password"
              className="input"
              type="password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              autoComplete="current-password"
              required
            />
          </div>

          <button className="btn" type="submit" disabled={busy} style={{ width: '100%' }}>
            {busy ? 'Signing in…' : 'Log in'}
          </button>

          <p className="login-hint">
            Demo accounts: <strong>admin</strong> / iCareAdmin@2026 ·{' '}
            <strong>personnel</strong> / Staff@2026
          </p>
        </form>
      </div>
    </div>
  );
}
