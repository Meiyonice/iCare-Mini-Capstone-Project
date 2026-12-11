import { useCallback, useEffect, useRef, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';

import { api, errorMessage } from '../api/client';
import PasswordField from '../components/PasswordField';
import PasswordRules from '../components/PasswordRules';
import { isStrongPassword } from '../lib/passwordPolicy';
import { useAuth } from '../auth/AuthContext';
import Avatar from '../components/Avatar';
import ConfirmDialog from '../components/ConfirmDialog';
import CropModal from '../components/CropModal';
import Icon from '../components/Icon';
import { EmptyState, ErrorBanner, formatDateTime } from '../components/ui';
import {
  reducedMotion,
  rememberFilters,
  rememberSidebar,
  setReducedMotion,
  setRememberFilters,
  setRememberSidebar,
} from '../preferences';
import { THEMES } from '../theme';

/**
 * The one account destination: Profile, Personalization and Security.
 *
 * Nothing here is a second settings surface — the profile menu and the topbar
 * both route into these three sections. Administrator system settings live
 * under Settings and are deliberately separate from a person's own choices.
 */

const SECTIONS = [
  { id: 'profile', label: 'Profile' },
  { id: 'personalization', label: 'Personalization' },
  { id: 'security', label: 'Security' },
];

const OFFICIAL_FIELDS = [
  ['full_name', 'Full name', 'Your official name on school records'],
  ['department', 'Department', 'The office or department you belong to'],
  ['position', 'Position', 'Your school position or designation'],
];

const BLANK_REQUEST = { field: 'full_name', requested_value: '', reason: '' };

const BLANK_PASSWORDS = {
  current_password: '',
  new_password: '',
  new_password_confirm: '',
};

const STATUS_TONES = {
  pending: { bg: 'var(--status-review-bg)', fg: 'var(--status-review-fg)' },
  approved: { bg: 'var(--status-resolved-bg)', fg: 'var(--status-resolved-fg)' },
  rejected: { bg: 'var(--danger-bg)', fg: 'var(--danger)' },
};

export default function AccountPage() {
  const {
    user,
    logout,
    updateProfile,
    refreshUser,
    uploadAvatar,
    removeAvatar,
    changePassword,
    setThemePreference,
  } = useAuth();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const requestedSection = params.get('section');
  const section = SECTIONS.some((entry) => entry.id === requestedSection)
    ? requestedSection
    : 'profile';

  const [pending, setPending] = useState(null);
  const [confirmAvatar, setConfirmAvatar] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [contact, setContact] = useState({ contact_email: '', contact_number: '' });
  const [contactBusy, setContactBusy] = useState(false);
  const [contactNotice, setContactNotice] = useState('');
  const [contactError, setContactError] = useState('');
  const [themeError, setThemeError] = useState('');
  const [requests, setRequests] = useState([]);
  const [requestsLoading, setRequestsLoading] = useState(true);
  const [requestForm, setRequestForm] = useState(BLANK_REQUEST);
  const [requestBusy, setRequestBusy] = useState(false);
  const [requestError, setRequestError] = useState('');
  const [requestNotice, setRequestNotice] = useState('');
  const [themeBusy, setThemeBusy] = useState('');
  const [themeSlow, setThemeSlow] = useState(false);
  const themeTimer = useRef(null);
  const [sidebarRemembered, setSidebarRemembered] = useState(rememberSidebar);
  const [remember, setRemember] = useState(rememberFilters);
  const [motion, setMotion] = useState(reducedMotion);
  const [passwords, setPasswords] = useState(BLANK_PASSWORDS);
  const avatarInputRef = useRef(null);

  useEffect(() => {
    setContact({
      contact_email: user?.contact_email || '',
      contact_number: user?.contact_number || '',
    });
  }, [user?.contact_email, user?.contact_number]);

  // The Security tab owns these values only while it is open. Clearing them on
  // every section change means switching tabs cannot bring a previously typed
  // password back into the form, and nothing is left in component state after
  // the reader leaves. Passwords are never written to storage anywhere.
  useEffect(() => {
    setPasswords(BLANK_PASSWORDS);
  }, [section]);

  useEffect(
    () => () => {
      if (themeTimer.current) window.clearTimeout(themeTimer.current);
    },
    [],
  );

  // The rail has its own toggle button. Remembering is a separate switch, so
  // this page does not need to follow the rail's expanded/collapsed state.

  const loadRequests = useCallback(async () => {
    setRequestsLoading(true);
    const result = await api('/api/auth/change-requests/');
    if (result.ok) setRequests(result.data);
    else setRequestError(errorMessage(result.data, 'Could not load your change requests.'));
    setRequestsLoading(false);
  }, []);

  useEffect(() => {
    loadRequests();
  }, [loadRequests]);

  const goTo = (next) => {
    setError('');
    setNotice('');
    setParams(next === 'profile' ? {} : { section: next }, { replace: true });
  };

  const handleFile = (event) => {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (file) setPending(file);
  };

  const saveAvatar = async (cropped) => {
    setBusy(true);
    setError('');
    const result = await uploadAvatar(cropped);
    setBusy(false);
    if (result.ok) {
      setPending(null);
      setNotice('Profile picture updated.');
    } else {
      setError(errorMessage(result.data, 'Could not upload the picture.'));
    }
  };

  const dropAvatar = async () => {
    setBusy(true);
    setError('');
    const result = await removeAvatar();
    setBusy(false);
    setConfirmAvatar(false);
    if (result.ok) setNotice('Profile picture removed.');
    else setError(errorMessage(result.data, 'Could not remove the picture.'));
  };

  const saveContact = async (event) => {
    event.preventDefault();
    setContactBusy(true);
    setContactNotice('');
    setContactError('');

    const email = contact.contact_email.trim().toLowerCase();
    const currentEmail = (user?.contact_email || '').toLowerCase();

    const numberResult = await updateProfile({
      contact_number: contact.contact_number.trim(),
    });
    if (!numberResult.ok) {
      setContactBusy(false);
      setContactError(errorMessage(numberResult.data, 'Could not save your contact details.'));
      return;
    }

    if (!email || email === currentEmail) {
      setContactBusy(false);
      setContactNotice('Contact details saved.');
      return;
    }

    // A new address is never trusted just because it was typed. The server
    // emails a link and keeps the previous verified address in use until the
    // owner confirms it.
    const emailResult = await api('/api/auth/email/change/', {
      method: 'POST',
      body: { email },
    });
    setContactBusy(false);
    if (!emailResult.ok) {
      // The server forgets a pending address when delivery fails, so pull the
      // fresh user instead of leaving a stale "verification sent" banner up.
      await refreshUser();
      setContactError(
        errorMessage(emailResult.data, 'Could not send the verification email.'),
      );
      return;
    }
    await refreshUser();
    setContactNotice(
      `Verification sent to ${email}. Your current verified email stays the recovery address until you confirm the new one.`,
    );
  };

  const resendVerification = async () => {
    if (!user?.pending_email) return;
    setContactBusy(true);
    setContactError('');
    setContactNotice('');
    const result = await api('/api/auth/email/change/', {
      method: 'POST',
      body: { email: user.pending_email },
    });
    setContactBusy(false);
    if (!result.ok) {
      // Same as above: no pending banner when the new send also fails.
      await refreshUser();
      setContactError(
        errorMessage(result.data, 'Could not resend the verification email.'),
      );
      return;
    }
    await refreshUser();
    setContactNotice(`Verification sent again to ${user.pending_email}.`);
  };

  const submitRequest = async (event) => {
    event.preventDefault();
    setRequestBusy(true);
    setRequestError('');
    setRequestNotice('');
    const result = await api('/api/auth/change-requests/', {
      method: 'POST',
      body: requestForm,
    });
    setRequestBusy(false);
    if (result.ok) {
      setRequestForm(BLANK_REQUEST);
      setRequestNotice('Request submitted. An administrator will review it.');
      loadRequests();
    } else {
      setRequestError(errorMessage(result.data, 'Could not submit the request.'));
    }
  };

  const chooseTheme = async (value) => {
    setThemeError('');
    setThemeBusy(value);
    setThemeSlow(false);
    // Only show a saving note when the request is actually slow; a normal save
    // finishes before the note appears.
    themeTimer.current = window.setTimeout(() => setThemeSlow(true), 600);
    const result = await setThemePreference(value);
    if (themeTimer.current) window.clearTimeout(themeTimer.current);
    themeTimer.current = null;
    setThemeSlow(false);
    setThemeBusy('');
    if (!result.ok) {
      setThemeError(
        errorMessage(result.data, 'Could not save your appearance preference.'),
      );
    }
  };

  // Interface preferences are per device: they are written to local storage and
  // the app follows them immediately, without a reload.
  const chooseRememberSidebar = () => {
    const next = !sidebarRemembered;
    setSidebarRemembered(next);
    setRememberSidebar(next);
  };

  const chooseRememberFilters = () => {
    const next = !remember;
    setRemember(next);
    setRememberFilters(next);
  };

  const chooseMotion = () => {
    const next = !motion;
    setMotion(next);
    setReducedMotion(next);
  };

  const submitPassword = async (event) => {
    event.preventDefault();
    if (!isStrongPassword(passwords.new_password)) {
      setError('Choose a password that meets every requirement listed under the field.');
      return;
    }
    if (passwords.new_password !== passwords.new_password_confirm) {
      setError('The two passwords do not match.');
      return;
    }
    setBusy(true);
    setError('');
    const result = await changePassword(passwords);
    setBusy(false);
    if (result.ok) {
      setPasswords(BLANK_PASSWORDS);
      await logout();
      navigate('/login?changed=1', { replace: true });
      return;
    }
    setError(errorMessage(result.data, 'Could not change the password.'));
  };

  const pendingFields = new Set(
    requests.filter((entry) => entry.status === 'pending').map((entry) => entry.field),
  );

  return (
    <>
      <section className="card account-identity">
        <Avatar user={user} size={64} />
        <div className="account-identity-copy">
          <h2>{user?.full_name || user?.username}</h2>
          <p className="muted">
            {user?.role_label} · Account ID <span className="mono">{user?.username}</span>
          </p>
        </div>
        <div className="account-identity-meta">
          <span className="muted tiny">Department</span>
          <strong>{user?.department_name || user?.department || '—'}</strong>
          <span className="muted tiny">Position</span>
          <strong>{user?.position || '—'}</strong>
        </div>
      </section>

      <div className="tabs" role="tablist" aria-label="Account sections">
        {SECTIONS.map((entry) => (
          <button
            key={entry.id}
            type="button"
            role="tab"
            aria-selected={section === entry.id}
            className={`tab${section === entry.id ? ' active' : ''}`}
            onClick={() => goTo(entry.id)}
          >
            {entry.label}
          </button>
        ))}
      </div>

      {section === 'profile' ? (
        <div className="account-sections profile-sections">
          <section className="card account-photo">
            <h2>Profile picture</h2>
            <div className="row" style={{ gap: 14, flexWrap: 'wrap' }}>
              <Avatar user={user} size={72} />
              <div className="row" style={{ gap: 8, flexWrap: 'wrap' }}>
                <button
                  type="button"
                  className="btn ghost small"
                  onClick={() => avatarInputRef.current?.click()}
                  disabled={busy}
                >
                  <Icon name="camera" size={14} /> Change picture
                </button>
                {user?.avatar_url ? (
                  <button
                    type="button"
                    className="btn ghost small"
                    onClick={() => setConfirmAvatar(true)}
                    disabled={busy}
                  >
                    Remove
                  </button>
                ) : null}
              </div>
            </div>
            <input
              ref={avatarInputRef}
              type="file"
              accept="image/*"
              hidden
              onChange={handleFile}
            />
            <p className="muted tiny account-hint">
              Crop and resize a photo here, or remove it to return to your initials. Picture
              changes take effect immediately.
            </p>
            {notice ? <div className="success-banner">{notice}</div> : null}
            <ErrorBanner message={error && section === 'profile' ? error : ''} />
          </section>

          <section className="card account-contact">
            <h2>Contact details</h2>
            <p className="muted tiny account-hint">
              Password recovery links go to a verified email. Your Account ID, not your email
              address, is what you sign in with. A new address is verified before it replaces
              the current one.
            </p>
            <form onSubmit={saveContact} className="form-grid">
              <div className="field">
                <label htmlFor="account-email">Contact email</label>
                <input
                  id="account-email"
                  className="input"
                  type="email"
                  autoComplete="email"
                  value={contact.contact_email}
                  onChange={(event) =>
                    setContact({ ...contact, contact_email: event.target.value })
                  }
                  placeholder="name@school.edu.ph"
                />
                <div className="contact-email-state">
                  {user?.contact_email ? (
                    user.contact_email_verified ? (
                      <span className="verified-note">
                        <Icon name="check" size={13} /> Verified — used for password recovery
                      </span>
                    ) : (
                      <span className="muted tiny">
                        Not verified — enter it and save to receive a verification link.
                      </span>
                    )
                  ) : (
                    <span className="muted tiny">
                      Add an email and verify it to enable password recovery by email.
                    </span>
                  )}
                  {user?.pending_email ? (
                    <span className="muted tiny pending-email-row">
                      <span>
                        Verification sent to <strong>{user.pending_email}</strong>. Check your
                        inbox; the current verified email stays in use until then.
                      </span>
                      <button
                        type="button"
                        className="login-link"
                        onClick={resendVerification}
                        disabled={contactBusy}
                      >
                        Resend verification
                      </button>
                    </span>
                  ) : null}
                </div>
              </div>
              <div className="field">
                <label htmlFor="account-number">Mobile number (optional)</label>
                <input
                  id="account-number"
                  className="input"
                  type="tel"
                  autoComplete="tel"
                  value={contact.contact_number}
                  onChange={(event) =>
                    setContact({ ...contact, contact_number: event.target.value })
                  }
                  placeholder="+63 917 123 4567"
                />
              </div>
              <div className="full row between">
                {contactNotice ? (
                  <span className="muted tiny">{contactNotice}</span>
                ) : (
                  <span className="muted tiny">
                    Leave the number blank if you prefer not to share one.
                  </span>
                )}
                <button className="btn" type="submit" disabled={contactBusy}>
                  {contactBusy ? 'Saving…' : 'Save contact details'}
                </button>
              </div>
              {contactError ? <div className="full error-banner">{contactError}</div> : null}
            </form>
          </section>

          <section className="card account-official">
            <h2>Official information</h2>
            <p className="muted tiny account-hint">
              Name, department and position are official records. Ask for a change and an
              administrator will review it; the current value stays in place until then. You
              cannot approve your own request.
            </p>

            <dl className="detail-list official-list">
              {OFFICIAL_FIELDS.map(([key, label, hint]) => (
                <div key={key}>
                  <dt>
                    {label}
                    <span className="muted tiny official-hint">{hint}</span>
                  </dt>
                  <dd>
                    {user?.[key] || '—'}
                    {pendingFields.has(key) ? (
                      <span className="pill pending-pill">Awaiting review</span>
                    ) : null}
                  </dd>
                </div>
              ))}
              <div>
                <dt>
                  Account ID
                  <span className="muted tiny official-hint">
                    Issued by the school. It is never changed from this page.
                  </span>
                </dt>
                <dd className="mono">{user?.username}</dd>
              </div>
            </dl>

            <form onSubmit={submitRequest} className="form-grid request-form">
              <div className="field">
                <label htmlFor="request-field">What should change?</label>
                <select
                  id="request-field"
                  className="select"
                  value={requestForm.field}
                  onChange={(event) =>
                    setRequestForm({ ...requestForm, field: event.target.value })
                  }
                >
                  {OFFICIAL_FIELDS.map(([key, label]) => (
                    <option key={key} value={key}>
                      {label}
                    </option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label htmlFor="request-value">Correct value</label>
                <input
                  id="request-value"
                  className="input"
                  value={requestForm.requested_value}
                  onChange={(event) =>
                    setRequestForm({ ...requestForm, requested_value: event.target.value })
                  }
                  required
                />
              </div>
              <div className="field full">
                <label htmlFor="request-reason">Reason</label>
                <input
                  id="request-reason"
                  className="input"
                  value={requestForm.reason}
                  onChange={(event) =>
                    setRequestForm({ ...requestForm, reason: event.target.value })
                  }
                  placeholder="e.g. Name changed after marriage; corrected spelling on my diploma"
                  required
                />
              </div>
              {requestError ? <div className="full error-banner">{requestError}</div> : null}
              {requestNotice ? <div className="full success-banner">{requestNotice}</div> : null}
              <div className="full row" style={{ justifyContent: 'flex-end' }}>
                <button className="btn" type="submit" disabled={requestBusy}>
                  {requestBusy ? 'Submitting…' : 'Submit change request'}
                </button>
              </div>
            </form>

            <h3 className="account-subhead">Your requests</h3>
            {requestsLoading ? (
              <EmptyState compact>Loading your requests…</EmptyState>
            ) : requests.length === 0 ? (
              <EmptyState compact>You have not requested any official changes.</EmptyState>
            ) : (
              <div className="request-list">
                {requests.map((entry) => {
                  const tone = STATUS_TONES[entry.status] || STATUS_TONES.pending;
                  return (
                    <div className="request-row" key={entry.id}>
                      <div className="request-copy">
                        <strong>{entry.field_label}</strong>
                        <span className="muted tiny">
                          {entry.current_value || '—'} → {entry.requested_value}
                        </span>
                        {entry.reason ? (
                          <span className="muted tiny">Reason: {entry.reason}</span>
                        ) : null}
                        {entry.decision_reason ? (
                          <span className="muted tiny">
                            Reviewer: {entry.decision_reason}
                          </span>
                        ) : null}
                      </div>
                      <div className="request-meta">
                        <span className="pill" style={{ background: tone.bg, color: tone.fg }}>
                          {entry.status_label}
                        </span>
                        <span className="muted tiny">
                          {formatDateTime(entry.created_at)}
                        </span>
                        {entry.decided_by_name ? (
                          <span className="muted tiny">by {entry.decided_by_name}</span>
                        ) : null}
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </section>
        </div>
      ) : null}

      {section === 'personalization' ? (
        <div className="account-sections">
          <section className="card account-appearance">
            <h2>Appearance</h2>
            <p className="muted tiny account-hint">
              Applies to your account on every device you sign in from. It does not change
              what other people see; system-wide configuration stays with administrators.
            </p>
            <div className="theme-options" role="radiogroup" aria-label="Appearance">
              {THEMES.map((theme) => {
                const selected =
                  (themeBusy || user?.theme_preference || 'system') === theme.value;
                return (
                  <button
                    key={theme.value}
                    type="button"
                    role="radio"
                    aria-checked={selected}
                    className={`theme-option${selected ? ' selected' : ''}`}
                    onClick={() => chooseTheme(theme.value)}
                    disabled={Boolean(themeBusy)}
                  >
                    <span className="theme-option-icon">
                      <Icon name={theme.icon} size={20} />
                    </span>
                    <span className="theme-option-copy">
                      <strong>{theme.label}</strong>
                      <span className="muted tiny">{theme.description}</span>
                    </span>
                    <span className="theme-option-check" aria-hidden>
                      {selected ? <Icon name="check" size={14} /> : null}
                    </span>
                  </button>
                );
              })}
            </div>
            {themeSlow ? <p className="muted tiny">Saving appearance…</p> : null}
            <ErrorBanner message={themeError} />
          </section>

          <section className="card account-prefs">
            <h2>Interface preferences</h2>
            <p className="muted tiny account-hint">
              These apply to this browser only and are stored on this device. Appearance
              above follows your account to every device you sign in from.
            </p>
            <div className="switch-list">
              <div className="switch-row">
                <div className="switch-copy">
                  <strong>Remember sidebar state</strong>
                  <span className="muted tiny">
                    Reopen iCare with the sidebar exactly as you left it. Turn this off to
                    start with the full sidebar each visit.
                  </span>
                </div>
                <button
                  type="button"
                  role="switch"
                  className="switch"
                  aria-checked={sidebarRemembered}
                  aria-label="Remember sidebar state"
                  onClick={chooseRememberSidebar}
                />
              </div>
              <div className="switch-row">
                <div className="switch-copy">
                  <strong>Remember report filters</strong>
                  <span className="muted tiny">
                    Keep the filters you last set on the Reports page for your next visit.
                  </span>
                </div>
                <button
                  type="button"
                  role="switch"
                  className="switch"
                  aria-checked={remember}
                  aria-label="Remember report filters"
                  onClick={chooseRememberFilters}
                />
              </div>
              <div className="switch-row">
                <div className="switch-copy">
                  <strong>Reduce motion</strong>
                  <span className="muted tiny">
                    Turn off the sidebar slide, fades and other decorative animation.
                  </span>
                </div>
                <button
                  type="button"
                  role="switch"
                  className="switch"
                  aria-checked={motion}
                  aria-label="Reduce motion"
                  onClick={chooseMotion}
                />
              </div>
            </div>
          </section>
        </div>
      ) : null}

      {section === 'security' ? (
        <div className="account-sections">
          <section className="card account-password">
            <h2>Change password</h2>
            <p className="muted tiny account-hint">
              Signed in as <strong>{user?.username}</strong>. You will be asked to sign in
              again after the change.
            </p>
            <ErrorBanner message={error} />
            <form onSubmit={submitPassword} className="form-grid">
              <PasswordField
                className="field full"
                id="account-current"
                label="Current password"
                placeholder="Enter your current password"
                autoComplete="current-password"
                value={passwords.current_password}
                onChange={(event) =>
                  setPasswords({ ...passwords, current_password: event.target.value })
                }
                required
              />
              <PasswordField
                id="account-new"
                label="New password"
                placeholder="At least 12 characters"
                autoComplete="new-password"
                minLength={12}
                value={passwords.new_password}
                onChange={(event) =>
                  setPasswords({ ...passwords, new_password: event.target.value })
                }
                required
              />
              <PasswordField
                id="account-confirm"
                label="Confirm new password"
                placeholder="Repeat the new password"
                autoComplete="new-password"
                minLength={12}
                value={passwords.new_password_confirm}
                onChange={(event) =>
                  setPasswords({ ...passwords, new_password_confirm: event.target.value })
                }
                required
              />
              <div className="full">
                <PasswordRules value={passwords.new_password} />
              </div>
              <div className="full row between">
                <span className="muted tiny">
                  The backend applies the same rules on save.
                </span>
                <button className="btn" type="submit" disabled={busy}>
                  {busy ? 'Saving…' : 'Change password'}
                </button>
              </div>
            </form>
          </section>

          <section className="card account-access">
            <h2>Account access</h2>
            <dl className="detail-list">
              <div>
                <dt>Role</dt>
                <dd>{user?.role_label}</dd>
              </div>
              <div>
                <dt>Account ID</dt>
                <dd className="mono">{user?.username}</dd>
              </div>
              <div>
                <dt>Department</dt>
                <dd>{user?.department_name || 'No office'}</dd>
              </div>
            </dl>
            <p className="muted tiny account-hint">
              Role, account status and permissions are managed by an administrator. If any of
              them look wrong, contact the school administrator rather than editing them here.
            </p>
          </section>
        </div>
      ) : null}

      {pending ? (
        <CropModal
          file={pending}
          busy={busy}
          onCancel={() => setPending(null)}
          onComplete={saveAvatar}
        />
      ) : null}

      <ConfirmDialog
        open={confirmAvatar}
        title="Remove your profile picture?"
        message="Your initials will be shown instead. You can upload a new picture at any time."
        confirmLabel="Remove picture"
        busy={busy}
        onConfirm={dropAvatar}
        onCancel={() => (busy ? null : setConfirmAvatar(false))}
      />
    </>
  );
}
