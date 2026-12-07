import { useState } from 'react';

import { errorMessage } from '../api/client';
import { isStrongPassword } from '../lib/passwordPolicy';
import PasswordRules from './PasswordRules';
import { useAuth } from '../auth/AuthContext';
import { ErrorBanner } from './ui';
import Icon from './Icon';

/**
 * Shown when an administrator reset the password. The API refuses every other
 * endpoint for this session, so the gate cannot simply be dismissed.
 */
export default function PasswordChangeGate() {
  const { changePassword, logout } = useAuth();
  const [form, setForm] = useState({ current_password: '', new_password: '', new_password_confirm: '' });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const submit = async (event) => {
    event.preventDefault();
    if (!isStrongPassword(form.new_password)) {
      setError('Choose a password that meets every requirement listed below.');
      return;
    }
    setBusy(true);
    setError('');
    const result = await changePassword(form);
    setBusy(false);
    if (!result.ok) {
      setError(errorMessage(result.data, 'Could not change the password.'));
      return;
    }
    await logout();
    window.location.assign('/login?changed=1');
  };

  return (
    <div className="modal-backdrop" role="presentation">
      <form className="modal password-gate" onSubmit={submit} role="dialog" aria-modal="true">
        <span className="login-eyebrow">Action required</span>
        <h3 style={{ marginTop: 12 }}>Set a new password</h3>
        <p className="muted" style={{ fontSize: 13, lineHeight: 1.6, marginBottom: 16 }}>
          An administrator reset your password. Choose a new one to continue to the dashboard.
        </p>

        <ErrorBanner message={error} />

        <div className="form-grid">
          <div className="field full">
            <label htmlFor="gate-current">Temporary password</label>
            <input
              id="gate-current"
              className="input"
              type="password"
              autoComplete="current-password"
              value={form.current_password}
              onChange={(event) => setForm({ ...form, current_password: event.target.value })}
              required
            />
          </div>
          <div className="field full">
            <label htmlFor="gate-new">New password</label>
            <input
              id="gate-new"
              className="input"
              type="password"
              autoComplete="new-password"
              minLength={12}
              value={form.new_password}
              onChange={(event) => setForm({ ...form, new_password: event.target.value })}
              required
            />
          </div>
          <div className="full">
            <PasswordRules value={form.new_password} />
          </div>
          <div className="field full">
            <label htmlFor="gate-confirm">Confirm new password</label>
            <input
              id="gate-confirm"
              className="input"
              type="password"
              autoComplete="new-password"
              minLength={12}
              value={form.new_password_confirm}
              onChange={(event) => setForm({ ...form, new_password_confirm: event.target.value })}
              required
            />
          </div>
          <div className="full">
            <button className="btn" type="submit" disabled={busy}>
              <Icon name="key" size={16} />
              {busy ? 'Saving…' : 'Change password and sign in again'}
            </button>
          </div>
        </div>
      </form>
    </div>
  );
}
