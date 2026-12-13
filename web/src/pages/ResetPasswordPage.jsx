import { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';

import { api, errorMessage } from '../api/client';
import AuthFrame from '../components/AuthFrame';
import Icon from '../components/Icon';
import PasswordRules from '../components/PasswordRules';
import { ErrorBanner } from '../components/ui';
import { isStrongPassword } from '../lib/passwordPolicy';
import { useDocumentTitle } from '../lib/useDocumentTitle';

const BLANK = { new_password: '', new_password_confirm: '' };

export default function ResetPasswordPage() {
  useDocumentTitle('Reset password');
  const [params] = useSearchParams();
  const token = params.get('token') || '';

  const [form, setForm] = useState(BLANK);
  const [showNew, setShowNew] = useState(false);
  const [showConfirm, setShowConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [done, setDone] = useState(false);
  // The backend answers whether the link is still usable, without spending it,
  // so an expired link is reported before the reader types a password.
  const [linkState, setLinkState] = useState(token ? 'checking' : 'missing');
  const [checkAttempt, setCheckAttempt] = useState(0);

  useEffect(() => {
    if (!token) return undefined;
    let cancelled = false;
    (async () => {
      const result = await api(
        `/api/auth/recovery/check/?token=${encodeURIComponent(token)}`,
      );
      if (cancelled) return;
      if (result.ok) setLinkState(result.data?.valid ? 'valid' : 'invalid');
      else if (result.status === 429) setLinkState('throttled');
      else if (result.status === 0) setLinkState('offline');
      else setLinkState('invalid');
    })();
    return () => {
      cancelled = true;
    };
  }, [token, checkAttempt]);

  const retryCheck = () => {
    setLinkState('checking');
    setCheckAttempt((value) => value + 1);
  };

  const submit = async (event) => {
    event.preventDefault();
    setError('');
    if (!isStrongPassword(form.new_password)) {
      setError('Choose a password that meets every requirement listed under the field.');
      return;
    }
    if (form.new_password !== form.new_password_confirm) {
      setError('The two passwords do not match.');
      return;
    }

    setBusy(true);
    const result = await api('/api/auth/recovery/confirm/', {
      method: 'POST',
      body: {
        token,
        new_password: form.new_password,
        new_password_confirm: form.new_password_confirm,
      },
    });
    setBusy(false);

    if (result.ok) {
      setForm(BLANK);
      setDone(true);
      return;
    }
    setError(errorMessage(result.data, 'Could not reset the password. Request a new link.'));
  };

  if (linkState === 'checking') {
    return (
      <AuthFrame title="Checking your link" subtitle="One moment.">
        <p className="muted tiny">Checking whether this reset link is still valid…</p>
      </AuthFrame>
    );
  }

  if (linkState === 'throttled' || linkState === 'offline') {
    return (
      <AuthFrame
        title={linkState === 'throttled' ? 'Too many attempts' : 'Cannot reach iCare'}
        subtitle={
          linkState === 'throttled'
            ? 'Wait a minute, then try again.'
            : 'Check your connection, then try again.'
        }
        footer={
          <p className="login-legal login-legal-links">
            <Link className="login-link" to="/forgot-password">
              Request a new link
            </Link>
            <Link className="login-link" to="/login">
              Back to sign in
            </Link>
          </p>
        }
      >
        <div className="error-banner">
          {linkState === 'throttled'
            ? 'This page asked the server too many times. Your link is not used up; wait a minute and try again.'
            : 'The server did not answer, so the link could not be checked. Your link is not used up.'}
        </div>
        <button className="btn login-submit" type="button" onClick={retryCheck}>
          Try again
        </button>
      </AuthFrame>
    );
  }

  if (linkState === 'invalid') {
    return (
      <AuthFrame
        title="This link has expired"
        subtitle="A reset link works once and expires after 15 minutes."
        footer={
          <p className="login-legal login-legal-links">
            <Link className="login-link" to="/forgot-password">
              Request a new link
            </Link>
            <Link className="login-link" to="/login">
              Back to sign in
            </Link>
          </p>
        }
      >
        <div className="error-banner">
          This link is no longer valid. It may have expired, or the password may already have
          been reset with it. Request a new link to continue.
        </div>
      </AuthFrame>
    );
  }

  if (!token) {
    return (
      <AuthFrame
        title="Reset link missing"
        subtitle="This page needs the link from your recovery email."
        footer={
          <p className="login-legal login-legal-links">
            <Link className="login-link" to="/forgot-password">
              Request a new link
            </Link>
            <Link className="login-link" to="/login">
              Back to sign in
            </Link>
          </p>
        }
      >
        <div className="error-banner">
          Open the link in your recovery email, or request a new one.
        </div>
      </AuthFrame>
    );
  }

  if (done) {
    return (
      <AuthFrame
        title="Password reset"
        subtitle="Your new password is ready."
        footer={
          <p className="login-legal">
            <Link className="login-link" to="/login?changed=1">
              Sign in with your new password
            </Link>
          </p>
        }
      >
        <div className="success-banner">
          Password reset. For your security, all existing sessions were signed out.
        </div>
      </AuthFrame>
    );
  }

  return (
    <AuthFrame
      title="Choose a new password"
      subtitle="Choose a strong password. The link expires in 15 minutes and works once."
      footer={
        <p className="login-legal login-legal-links">
          <Link className="login-link" to="/forgot-password">
            Request a new link
          </Link>
          <Link className="login-link" to="/login">
            Back to sign in
          </Link>
        </p>
      }
    >
      <ErrorBanner message={error} />
      <form onSubmit={submit}>
        <div className="field">
          <label htmlFor="reset-new">New password</label>
          <div className="login-input has-toggle">
            <Icon name="lock" className="lead" size={18} />
            <input
              id="reset-new"
              type={showNew ? 'text' : 'password'}
              value={form.new_password}
              onChange={(event) => setForm({ ...form, new_password: event.target.value })}
              autoComplete="new-password"
              minLength={12}
              placeholder="At least 12 characters"
              required
            />
            <button
              className="login-toggle"
              type="button"
              onClick={() => setShowNew((value) => !value)}
              aria-label={showNew ? 'Hide password' : 'Show password'}
              title={showNew ? 'Hide password' : 'Show password'}
            >
              <Icon name={showNew ? 'eye-off' : 'eye'} size={18} />
            </button>
          </div>
        </div>

        <div className="field">
          <label htmlFor="reset-confirm">Confirm new password</label>
          <div className="login-input has-toggle">
            <Icon name="lock" className="lead" size={18} />
            <input
              id="reset-confirm"
              type={showConfirm ? 'text' : 'password'}
              value={form.new_password_confirm}
              onChange={(event) =>
                setForm({ ...form, new_password_confirm: event.target.value })
              }
              autoComplete="new-password"
              minLength={12}
              placeholder="Repeat the new password"
              required
            />
            <button
              className="login-toggle"
              type="button"
              onClick={() => setShowConfirm((value) => !value)}
              aria-label={showConfirm ? 'Hide password' : 'Show password'}
              title={showConfirm ? 'Hide password' : 'Show password'}
            >
              <Icon name={showConfirm ? 'eye-off' : 'eye'} size={18} />
            </button>
          </div>
        </div>

        <PasswordRules value={form.new_password} />

        <button className="btn login-submit" type="submit" disabled={busy}>
          {busy ? (
            <>
              <span className="login-spinner" aria-hidden="true" />
              Saving…
            </>
          ) : (
            'Reset password'
          )}
        </button>
      </form>
    </AuthFrame>
  );
}
