import { useEffect, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';

import { api, errorMessage } from '../api/client';
import { useAuth } from '../auth/AuthContext';
import AuthFrame from '../components/AuthFrame';
import Icon from '../components/Icon';
import PasswordRules from '../components/PasswordRules';
import { ErrorBanner } from '../components/ui';
import { isStrongPassword } from '../lib/passwordPolicy';
import { useDocumentTitle } from '../lib/useDocumentTitle';

const BLANK = { new_password: '', new_password_confirm: '' };

/**
 * Public staff-invitation page.
 *
 * The link works without a session and shows only the invited person's name,
 * role and Account ID. Opening it activates nothing: the account becomes usable
 * only when a password that meets the existing policy is submitted.
 */
export default function StaffInvitationPage() {
  useDocumentTitle('Staff invitation');
  const [params] = useSearchParams();
  const token = params.get('token') || '';
  const navigate = useNavigate();
  const { user, logout } = useAuth();

  const [invite, setInvite] = useState(null);
  const [form, setForm] = useState(BLANK);
  const [showNew, setShowNew] = useState(false);
  const [showConfirm, setShowConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [done, setDone] = useState(null);
  const [signingOut, setSigningOut] = useState(false);
  const [linkState, setLinkState] = useState(token ? 'checking' : 'missing');
  const [linkMessage, setLinkMessage] = useState('');
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    if (!token) return undefined;
    let cancelled = false;
    (async () => {
      const result = await api(`/api/auth/invitation/?token=${encodeURIComponent(token)}`);
      if (cancelled) return;
      if (result.ok) {
        setInvite(result.data);
        setLinkState('valid');
      } else if (result.status === 429) {
        setLinkState('throttled');
      } else if (result.status === 0) {
        setLinkState('offline');
      } else {
        setLinkMessage(result.data?.message || 'This invitation link is not valid.');
        setLinkState('invalid');
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [token, attempt]);

  const retryCheck = () => {
    setLinkState('checking');
    setAttempt((value) => value + 1);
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
    const result = await api('/api/auth/invitation/accept/', {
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
      setDone({ accountId: result.data.account_id, message: result.data.detail });
      return;
    }
    setError(
      errorMessage(
        result.data,
        'The account could not be activated. Ask an iCare administrator to send a new invitation.',
      ),
    );
  };

  /**
   * Go to the sign-in screen with no other account in the way.
   *
   * This browser may still hold a session of another account: a shared
   * computer, or an administrator who opened the invitation link to try it.
   * The sign-in screen sends a signed-in person straight to the dashboard, so
   * without this the new staff member landed in the old account.
   */
  const goToSignIn = async () => {
    setSigningOut(true);
    if (user) await logout();
    setSigningOut(false);
    navigate('/login', { replace: true });
  };

  const loginFooter = (
    <p className="login-legal login-legal-links">
      <Link className="login-link" to="/login">
        Back to sign in
      </Link>
    </p>
  );

  if (linkState === 'checking') {
    return (
      <AuthFrame title="Checking your invitation" subtitle="One moment.">
        <p className="muted tiny">Checking whether this invitation link is still valid…</p>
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
        footer={loginFooter}
      >
        <div className="error-banner">
          {linkState === 'throttled'
            ? 'This page asked the server too many times. Your invitation is not used up; wait a minute and try again.'
            : 'The server did not answer, so the link could not be checked. Your invitation is not used up.'}
        </div>
        <button className="btn login-submit" type="button" onClick={retryCheck}>
          Try again
        </button>
      </AuthFrame>
    );
  }

  if (linkState === 'missing') {
    return (
      <AuthFrame
        title="Invitation link missing"
        subtitle="This page needs the link from your invitation email."
        footer={loginFooter}
      >
        <div className="error-banner">
          Open the link in your iCare invitation email. If you cannot find it, ask an
          administrator to send a new invitation.
        </div>
      </AuthFrame>
    );
  }

  if (linkState === 'invalid') {
    return (
      <AuthFrame
        title="This invitation cannot be used"
        subtitle="Ask an iCare administrator to send a new one."
        footer={loginFooter}
      >
        <div className="error-banner">{linkMessage}</div>
      </AuthFrame>
    );
  }

  if (done) {
    return (
      <AuthFrame title="Your account is ready" subtitle="Welcome to iCare.">
        <div className="success-banner">{done.message}</div>
        <p className="muted tiny">
          Your Account ID is <strong>{done.accountId}</strong>. Keep it safe: you type it
          with your new password every time you sign in.
        </p>
        {user ? (
          <p className="muted tiny">
            This browser is signed in as <strong>{user.full_name || user.username}</strong>.
            Signing in now will sign that account out first.
          </p>
        ) : null}
        <button
          className="btn login-submit"
          type="button"
          onClick={goToSignIn}
          disabled={signingOut}
        >
          {signingOut ? 'Signing out…' : 'Sign in to iCare'}
        </button>
      </AuthFrame>
    );
  }

  return (
    <AuthFrame
      title="Welcome to iCare"
      subtitle="You have been invited to join the school's concern-reporting system. Set a password to finish your account."
      footer={loginFooter}
      highlights={[
        {
          title: 'Your own password',
          body: 'Only you choose it. An administrator never sees it.',
          icon: (
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6">
              <rect x="4.5" y="10.5" width="15" height="9" rx="2.5" />
              <path d="M8 10.5V7.8a4 4 0 0 1 8 0v2.7" strokeLinecap="round" />
            </svg>
          ),
        },
        {
          title: 'For school staff',
          body: 'You will handle the concerns routed to your office.',
          icon: (
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6">
              <path d="M4.5 8.5 12 4.5l7.5 4v8L12 20.5l-7.5-4v-8Z" strokeLinejoin="round" />
              <path d="M4.5 8.5 12 12l7.5-3.5M12 12v8.5" strokeLinejoin="round" />
            </svg>
          ),
        },
      ]}
    >
      <div className="card" style={{ marginBottom: 16, padding: '12px 16px' }}>
        <strong>{invite.full_name}</strong>
        <p className="muted tiny" style={{ margin: '4px 0 0' }}>
          {invite.role_label}
          {invite.department ? ` · ${invite.department}` : ''}
          <br />
          Account ID: <span className="mono">{invite.account_id}</span>
          {invite.expires_in_days ? (
            <>
              <br />
              This link works for {invite.expires_in_days} more day
              {invite.expires_in_days === 1 ? '' : 's'}.
            </>
          ) : null}
        </p>
      </div>

      <ErrorBanner message={error} />
      <form onSubmit={submit}>
        <div className="field">
          <label htmlFor="invite-new">Choose a password</label>
          <div className="login-input has-toggle">
            <Icon name="lock" className="lead" size={18} />
            <input
              id="invite-new"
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
          <label htmlFor="invite-confirm">Confirm password</label>
          <div className="login-input has-toggle">
            <Icon name="lock" className="lead" size={18} />
            <input
              id="invite-confirm"
              type={showConfirm ? 'text' : 'password'}
              value={form.new_password_confirm}
              onChange={(event) =>
                setForm({ ...form, new_password_confirm: event.target.value })
              }
              autoComplete="new-password"
              minLength={12}
              placeholder="Repeat the password"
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
              Creating your account…
            </>
          ) : (
            'Create my account'
          )}
        </button>
      </form>
    </AuthFrame>
  );
}
