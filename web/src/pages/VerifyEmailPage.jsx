import { useEffect, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';

import { api, errorMessage, getSession } from '../api/client';
import { useAuth } from '../auth/AuthContext';
import AuthFrame from '../components/AuthFrame';
import { useDocumentTitle } from '../lib/useDocumentTitle';

export default function VerifyEmailPage() {
  useDocumentTitle('Verify your email');
  const [params] = useSearchParams();
  const token = params.get('token') || '';
  const { user, refreshUser } = useAuth();
  const [state, setState] = useState(token ? 'checking' : 'invalid');
  const [message, setMessage] = useState(
    token ? '' : 'This page needs the link from your verification email.',
  );
  // Tracks the token this page has already redeemed, so a re-render (or React
  // StrictMode's double effect) never consumes the single-use link twice.
  const startedFor = useRef('');

  useEffect(() => {
    if (!token) {
      setState('invalid');
      setMessage('This page needs the link from your verification email.');
      return;
    }
    if (startedFor.current === token) return;
    startedFor.current = token;
    setState('checking');
    setMessage('');
    (async () => {
      const result = await api('/api/auth/email/verify/', {
        method: 'POST',
        body: { token },
      });
      if (result.ok) {
        setState('ok');
        setMessage(result.data?.detail || 'Email verified.');
        // A signed-in person should see the verified state without a reload.
        // Check the stored session instead of waiting for the profile to load.
        if (getSession().access) await refreshUser();
      } else {
        setState('error');
        setMessage(errorMessage(result.data, 'This verification link is invalid or expired.'));
      }
    })();
  }, [token, refreshUser]);

  const destination = user ? '/account?section=profile' : '/login';
  const destinationLabel = user ? 'Back to Account Settings' : 'Back to sign in';

  return (
    <AuthFrame
      title="Verify your email"
      subtitle="Confirming an address lets iCare send password recovery instructions to it."
      footer={
        <p className="login-legal">
          <Link className="login-link" to={destination}>
            {destinationLabel}
          </Link>
        </p>
      }
    >
      {state === 'checking' ? (
        <p className="login-hint">Checking this verification link…</p>
      ) : null}
      {state === 'ok' ? <div className="success-banner">{message}</div> : null}
      {state === 'invalid' || state === 'error' ? (
        <>
          <div className="error-banner">{message}</div>
          <p className="login-hint">
            Sign in and request a new verification link from <strong>Account → Profile</strong>.
          </p>
        </>
      ) : null}
    </AuthFrame>
  );
}
