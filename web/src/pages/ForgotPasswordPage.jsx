import { useState } from 'react';
import { Link } from 'react-router-dom';

import { api, errorMessage } from '../api/client';
import AuthFrame from '../components/AuthFrame';
import Icon from '../components/Icon';
import { ErrorBanner } from '../components/ui';
import { useDocumentTitle } from '../lib/useDocumentTitle';

// The one answer the server gives, whatever the Account ID turns out to be.
const RECOVERY_MESSAGE =
  'If an account matches the information provided, password recovery instructions will be sent to its registered email address.';

export default function ForgotPasswordPage() {
  useDocumentTitle('Forgot password');
  const [accountId, setAccountId] = useState('');
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);
  const [message, setMessage] = useState(RECOVERY_MESSAGE);
  const [error, setError] = useState('');

  const submit = async (event) => {
    event.preventDefault();
    setBusy(true);
    setError('');
    const result = await api('/api/auth/recovery/request/', {
      method: 'POST',
      body: { account_id: accountId.trim() },
    });
    setBusy(false);
    if (result.ok) {
      setMessage(result.data?.detail || RECOVERY_MESSAGE);
      setSent(true);
      return;
    }
    setError(errorMessage(result.data, 'Could not request a recovery link. Try again.'));
  };

  return (
    <AuthFrame
      title="Forgot password?"
      subtitle="Enter your Account ID. Staff and administrators receive a reset link at the email address verified in Account Settings."
      footer={
        <p className="login-legal">
          <Link className="login-link" to="/login">
            Back to sign in
          </Link>
        </p>
      }
    >
      {sent ? (
        <>
          <div className="success-banner">{message}</div>
          <button className="btn login-submit" type="button" onClick={() => setSent(false)}>
            Use a different Account ID
          </button>
        </>
      ) : (
        <form onSubmit={submit}>
          <ErrorBanner message={error} />

          <div className="field">
            <label htmlFor="recovery-account">Account ID</label>
            <div className="login-input">
              <Icon name="user" className="lead" size={18} />
              <input
                id="recovery-account"
                value={accountId}
                onChange={(event) => setAccountId(event.target.value)}
                autoComplete="username"
                placeholder="Enter your account id"
                required
              />
            </div>
          </div>

          <button className="btn login-submit" type="submit" disabled={busy}>
            {busy ? (
              <>
                <span className="login-spinner" aria-hidden="true" />
                Sending…
              </>
            ) : (
              'Send recovery link'
            )}
          </button>
        </form>
      )}

      <p className="login-hint">
        Recovery mail goes only to an email you have already verified. If you no longer have
        access to your verified email address, please contact an administrator for assistance.
      </p>
      <p className="login-hint">
        Students reset their password from the iCare mobile app with their Student ID and SIS
        password.
      </p>
    </AuthFrame>
  );
}
