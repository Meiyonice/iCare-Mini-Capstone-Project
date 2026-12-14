import { useCallback, useEffect, useState } from 'react';

import { api, errorMessage } from '../api/client';
import { useLiveRefresh } from '../lib/useLiveRefresh';
import ConfirmDialog from '../components/ConfirmDialog';
import { useAuth } from '../auth/AuthContext';
import Avatar from '../components/Avatar';
import DataTable from '../components/DataTable';
import Icon from '../components/Icon';
import {
  EmptyState,
  ErrorBanner,
  Modal,
  formatDate,
  formatDateTimeFull,
  formatDateTimeShort,
} from '../components/ui';

const BLANK_STAFF = {
  username: '',
  full_name: '',
  role: 'personnel',
  department: '',
  position: '',
  contact_email: '',
  contact_number: '',
};

const ROLE_OPTIONS = [
  ['personnel', 'Department Personnel'],
  ['admin', 'Administrator'],
];

const REQUEST_STATUS_TABS = [
  ['all', 'All requests'],
  ['pending', 'Awaiting review'],
  ['approved', 'Approved'],
  ['rejected', 'Rejected'],
];

const REQUEST_TONES = {
  pending: { bg: 'var(--status-review-bg)', fg: 'var(--status-review-fg)' },
  approved: { bg: 'var(--status-resolved-bg)', fg: 'var(--status-resolved-fg)' },
  rejected: { bg: 'var(--danger-bg)', fg: 'var(--danger)' },
};

/** Review queue for official-information changes. Nobody reviews their own. */
function ChangeRequestPanel() {
  const [status, setStatus] = useState('all');
  const [rows, setRows] = useState([]);
  const [count, setCount] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(null);
  const [pending, setPending] = useState(null);

  const load = useCallback(async () => {
    setLoading(true);
    const result = await api(`/api/manage/change-requests/?status=${status}&page=${page}`);
    if (result.ok) {
      setRows(result.data.results);
      setCount(result.data.count);
      setError('');
    } else {
      setError(errorMessage(result.data, 'Could not load change requests.'));
    }
    setLoading(false);
  }, [status, page]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    setPage(1);
  }, [status]);

  const decide = async (row, decision, reason = '') => {
    const label = decision === 'approve' ? 'Approve' : 'Reject';
    setBusy(row.id);
    const result = await api(`/api/manage/change-requests/${row.id}/decision/`, {
      method: 'POST',
      body: { decision, reason },
    });
    setBusy(null);
    setPending(null);
    if (result.ok) {
      setNotice(`${label}d ${row.user_name}'s request. They have been notified.`);
      load();
    } else {
      setError(errorMessage(result.data, 'Could not record the decision.'));
    }
  };

  return (
    <>
      <div className="tabs">
        {REQUEST_STATUS_TABS.map(([value, label]) => (
          <button
            key={value}
            type="button"
            className={`tab${status === value ? ' active' : ''}`}
            onClick={() => setStatus(value)}
          >
            {label}
          </button>
        ))}
      </div>

      <ErrorBanner message={error} />
      {notice ? <div className="success-banner">{notice}</div> : null}

      {loading ? (
        <EmptyState>Loading change requests…</EmptyState>
      ) : rows.length === 0 ? (
        <EmptyState>
          {status === 'all' ? 'No change requests yet.' : `No ${status} change requests.`} Official
          name, department and position changes requested from an Account page appear here.
        </EmptyState>
      ) : (
        <div className="request-list">
          {rows.map((row) => {
            const tone = REQUEST_TONES[row.status] || REQUEST_TONES.pending;
            return (
              <article className="card request-row" key={row.id}>
                <div className="request-copy">
                  <strong>
                    {row.user_name} <span className="muted mono">{row.username}</span>
                  </strong>
                  <span className="muted tiny">
                    {row.field_label}: {row.current_value || '—'} → {row.requested_value}
                  </span>
                  <span className="muted tiny">Reason: {row.reason || 'Not given'}</span>
                  <span className="muted tiny">
                    Requested {formatDate(row.created_at)}
                    {row.decided_by_name ? ` · decided by ${row.decided_by_name}` : ''}
                    {row.decision_reason ? ` · ${row.decision_reason}` : ''}
                  </span>
                </div>
                <div className="request-meta">
                  <span className="pill" style={{ background: tone.bg, color: tone.fg }}>
                    {row.status_label}
                  </span>
                  {row.status === 'pending' ? (
                    <div className="row" style={{ gap: 6 }}>
                      <button
                        type="button"
                        className="btn small"
                        onClick={() => setPending({ row, decision: 'approve' })}
                        disabled={busy === row.id}
                        title={
                          busy === row.id
                            ? 'Recording the decision…'
                            : 'Approve this change request'
                        }
                      >
                        <Icon name="check" size={14} /> Approve
                      </button>
                      <button
                        type="button"
                        className="btn ghost small"
                        onClick={() => setPending({ row, decision: 'reject' })}
                        disabled={busy === row.id}
                        title={
                          busy === row.id
                            ? 'Recording the decision…'
                            : 'Reject this change request'
                        }
                      >
                        Reject
                      </button>
                    </div>
                  ) : null}
                </div>
              </article>
            );
          })}
        </div>
      )}

      {count > 0 ? (
        <div className="pagination">
          <span>
            {count} request{count === 1 ? '' : 's'} · page {page} of{' '}
            {Math.max(Math.ceil(count / 20), 1)}
          </span>
          <button
            type="button"
            className="btn ghost small"
            disabled={page <= 1 || loading}
            onClick={() => setPage((value) => Math.max(value - 1, 1))}
          >
            Previous
          </button>
          <button
            type="button"
            className="btn ghost small"
            disabled={page >= Math.max(Math.ceil(count / 20), 1) || loading}
            onClick={() => setPage((value) => value + 1)}
          >
            Next
          </button>
        </div>
      ) : null}

      <ConfirmDialog
        open={Boolean(pending)}
        title={pending?.decision === 'approve' ? 'Approve this change?' : 'Reject this change?'}
        message={
          pending
            ? `${pending.decision === 'approve' ? 'Approve' : 'Reject'} ${pending.row.user_name}'s ${pending.row.field_label.toLowerCase()} change?`
            : ''
        }
        confirmLabel={pending?.decision === 'approve' ? 'Approve change' : 'Reject change'}
        tone={pending?.decision === 'approve' ? 'primary' : 'danger'}
        busy={busy === pending?.row.id}
        reasonLabel="Note for the requester (optional)"
        reasonPlaceholder="Explain the decision if it helps the requester."
        onConfirm={(reason) => decide(pending.row, pending.decision, reason)}
        onCancel={() => setPending(null)}
      />
    </>
  );
}

function accountIdShape(role) {
  const year = new Date().getFullYear();
  if (role === 'admin') return `ADM-${year}-###`;
  return `STF-${year}-####`;
}

const ACCESS_TONES = {
  active: { bg: 'var(--status-resolved-bg)', fg: 'var(--status-resolved-fg)' },
  grace: { bg: 'var(--status-review-bg)', fg: 'var(--status-review-fg)' },
  expired: { bg: 'var(--status-closed-bg)', fg: 'var(--status-closed-fg)' },
  disabled: { bg: 'var(--danger-bg)', fg: 'var(--danger)' },
};

// The invitation's own state, not just "never activated". Cancelling a link
// leaves `is_pending` true (the account still has no password), so the row has
// to read the invitation status to show that the link is gone.
function invitationStatus(person) {
  const invitation = person?.invitation;
  if (!invitation) return '';
  if (invitation.status) return invitation.status;
  return invitation.expired ? 'expired' : 'pending';
}

function StatusPill({ person }) {
  if (person.is_deleted) {
    return (
      <span className="pill" style={{ background: 'var(--danger-bg)', color: 'var(--danger)' }}>
        Deleted
      </span>
    );
  }
  // An invited account that has not chosen a password yet. It is inactive, but
  // "Disabled" would read as a decision an administrator made.
  if (person.is_pending) {
    const status = invitationStatus(person);
    if (status === 'expired' || status === 'revoked') {
      return (
        <span className="pill" style={{ background: 'var(--status-closed-bg)', color: 'var(--status-closed-fg)' }}>
          {status === 'expired' ? 'Invitation expired' : 'Invitation cancelled'}
        </span>
      );
    }
    return (
      <span className="pill" style={{ background: 'var(--status-review-bg)', color: 'var(--status-review-fg)' }}>
        Invitation pending
      </span>
    );
  }
  return (
    <span
      className="pill"
      style={
        person.is_active
          ? { background: 'var(--status-resolved-bg)', color: 'var(--status-resolved-fg)' }
          : { background: 'var(--danger-bg)', color: 'var(--danger)' }
      }
    >
      {person.is_active ? 'Active' : 'Disabled'}
    </span>
  );
}

export default function PeoplePage() {
  const { user } = useAuth();
  const [tab, setTab] = useState('staff');
  const [role, setRole] = useState('');
  const [searchInput, setSearchInput] = useState('');
  const [search, setSearch] = useState('');
  const [access, setAccess] = useState('');
  const [page, setPage] = useState(1);
  const [data, setData] = useState({ count: 0, results: [] });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);
  const [confirmAction, setConfirmAction] = useState(null);
  const [confirmBusy, setConfirmBusy] = useState(false);
  const [modal, setModal] = useState(null);
  const [form, setForm] = useState(BLANK_STAFF);
  const [edit, setEdit] = useState(null);
  // Offices are code-defined; the form picks one so an account can never be
  // created in a department reports are not routed to.
  const [offices, setOffices] = useState([]);

  useEffect(() => {
    (async () => {
      const result = await api('/api/reports/departments/');
      if (result.ok) setOffices(result.data);
    })();
  }, []);

  useEffect(() => {
    const timer = setTimeout(() => {
      setSearch(searchInput);
      setPage(1);
    }, 350);
    return () => clearTimeout(timer);
  }, [searchInput]);

  // `quiet` is the background refresh: it keeps the table on screen and leaves
  // the last error alone, so a list never blinks back to "Loading accounts…".
  const load = useCallback(async ({ quiet = false } = {}) => {
    if (!quiet) setLoading(true);
    setError('');
    const params = new URLSearchParams({ page: String(page) });
    if (search) params.set('search', search);

    let endpoint = '/api/manage/students/';
    if (tab === 'staff') {
      endpoint = '/api/manage/users/';
      params.set('scope', 'staff');
      if (role) params.set('role', role);
    } else if (tab === 'deleted') {
      endpoint = '/api/manage/users/';
      params.set('include_deleted', 'true');
    } else if (access) {
      params.set('access', access);
    }

    const result = await api(`${endpoint}?${params.toString()}`);
    if (result.ok) {
      setData(result.data);
    } else if (!quiet) {
      setError(errorMessage(result.data, 'Could not load accounts.'));
    }
    setLoading(false);
  }, [tab, role, search, access, page]);

  useEffect(() => {
    if (tab === 'requests') return;
    load();
  }, [load, tab]);

  // An invited person who chooses a password, or another administrator who
  // edits an account, changes this list without touching this browser.
  useLiveRefresh(load, {
    enabled: tab !== 'requests' && !modal && !confirmAction,
  });

  const switchTab = (next) => {
    setTab(next);
    setPage(1);
    setSearchInput('');
    setSearch('');
    setAccess('');
    setRole('');
    setError('');
  };

  const openCreate = () => {
    setForm(BLANK_STAFF);
    setError('');
    setModal('create');
  };

  const openEdit = (person) => {
    setEdit({
      full_name: person.full_name || '',
      role: person.role,
      department: person.department || '',
      position: person.position || '',
      contact_email: person.contact_email || '',
      contact_number: person.contact_number || '',
      is_active: person.is_active,
    });
    setError('');
    setModal(person);
  };

  const createStaff = async (event) => {
    event.preventDefault();
    setBusy(true);
    setError('');
    const result = await api('/api/manage/users/', { method: 'POST', body: form });
    setBusy(false);
    // 502 means the account exists but its invitation email did not go out.
    // Closing the form and showing the pending row is what lets the
    // administrator resend, instead of creating a second account.
    if (result.ok || result.status === 502) {
      setModal(null);
      setForm(BLANK_STAFF);
      if (result.status === 502) setError(result.data.detail);
      else setNotice(result.data.detail);
      load();
    } else {
      setError(errorMessage(result.data, 'Could not create the account.'));
    }
  };

  const resendInvitation = async (person) => {
    setBusy(true);
    setError('');
    const result = await api(`/api/manage/users/${person.id}/invitation/`, {
      method: 'POST',
      body: {},
    });
    setBusy(false);
    if (result.ok) setNotice(result.data.detail);
    else setError(errorMessage(result.data, 'Could not send the invitation.'));
    load();
  };

  const cancelInvitation = (person) => {
    setConfirmAction({
      kind: 'invitation',
      person,
      title: 'Cancel this invitation?',
      message: `${person.full_name || person.username} will not be able to use the link that was emailed. You can send a new invitation later.`,
      confirmLabel: 'Cancel invitation',
    });
  };

  const runCancelInvitation = async () => {
    const person = confirmAction.person;
    setConfirmBusy(true);
    const result = await api(`/api/manage/users/${person.id}/invitation/`, { method: 'DELETE' });
    setConfirmBusy(false);
    setConfirmAction(null);
    if (result.ok) setNotice(result.data.detail);
    else setError(errorMessage(result.data, 'Could not cancel the invitation.'));
    load();
  };

  const saveEdit = async (event) => {
    event.preventDefault();
    setBusy(true);
    setError('');
    // Send only what changed. Sending role/is_active back unchanged used to
    // trip the self-edit guard even when the administrator only edited their
    // department or position.
    const payload = {};
    if (edit.contact_email !== (modal.contact_email || '')) {
      payload.contact_email = edit.contact_email;
    }
    if (edit.contact_number !== (modal.contact_number || '')) {
      payload.contact_number = edit.contact_number;
    }
    // Official details on your own account go through a change request; for
    // anyone else an administrator may edit them directly.
    if (modal.id !== user?.id) {
      if (edit.full_name !== (modal.full_name || '')) payload.full_name = edit.full_name;
      if (edit.department !== (modal.department || '')) payload.department = edit.department;
      if (edit.position !== (modal.position || '')) payload.position = edit.position;
    }
    const isSelf = modal.id === user?.id;
    if (!isSelf) {
      if (edit.role !== modal.role) payload.role = edit.role;
      if (edit.is_active !== modal.is_active) payload.is_active = edit.is_active;
    }
    if (Object.keys(payload).length === 0) {
      setBusy(false);
      setModal(null);
      return;
    }
    const result = await api(`/api/manage/users/${modal.id}/`, { method: 'PATCH', body: payload });
    setBusy(false);
    if (result.ok) {
      setNotice(`${result.data.full_name}'s account was updated.`);
      setModal(null);
      load();
    } else {
      setError(errorMessage(result.data, 'Could not update the account.'));
    }
  };

  const toggleActive = (person) => {
    setConfirmAction({
      kind: 'toggle',
      person,
      title: person.is_active ? 'Disable this account?' : 'Enable this account?',
      message: person.is_active
        ? `${person.full_name || person.username} will be signed out and cannot sign in until the account is enabled again.`
        : `${person.full_name || person.username}'s account will be re-enabled and they can sign in again.`,
      confirmLabel: person.is_active ? 'Disable account' : 'Enable account',
    });
  };

  const runToggleActive = async (person) => {
    setConfirmBusy(true);
    const result = await api(`/api/manage/users/${person.id}/`, {
      method: 'PATCH',
      body: { is_active: !person.is_active },
    });
    setConfirmBusy(false);
    setConfirmAction(null);
    if (result.ok) {
      setNotice(`${person.full_name} is now ${person.is_active ? 'disabled' : 'active'}.`);
      load();
    } else {
      setError(errorMessage(result.data, 'Could not update the account.'));
    }
  };

  const removeAccount = (person) => {
    setConfirmAction({
      kind: 'delete',
      person,
      title: 'Delete this account?',
      message: `${person.full_name || person.username}'s account will be deleted. Their reports and audit history are kept, but they will no longer be able to sign in.`,
      confirmLabel: 'Delete account',
    });
  };

  const runDeleteAccount = async (reason) => {
    const person = confirmAction.person;
    setConfirmBusy(true);
    const result = await api(`/api/manage/users/${person.id}/`, { method: 'DELETE', body: { reason } });
    setConfirmBusy(false);
    setConfirmAction(null);
    if (result.ok) {
      setNotice(`${person.full_name}'s account was deleted. Reports and audit history are preserved.`);
      load();
    } else {
      setError(errorMessage(result.data, 'Could not delete the account.'));
    }
  };

  const restoreAccount = async (person) => {
    const result = await api(`/api/manage/users/${person.id}/restore/`, { method: 'POST' });
    if (result.ok) {
      setNotice(`${person.full_name}'s account was restored.`);
      load();
    } else {
      setError(errorMessage(result.data, 'Could not restore the account.'));
    }
  };

  const pages = Math.max(Math.ceil(data.count / 20), 1);
  const activeFilters = (searchInput.trim() ? 1 : 0) + (role ? 1 : 0) + (access ? 1 : 0);

  const resetFilters = () => {
    setSearchInput('');
    setSearch('');
    setRole('');
    setAccess('');
    setPage(1);
  };

  return (
    <>
      <div className="tabs">
        <button type="button" className={`tab${tab === 'staff' ? ' active' : ''}`} onClick={() => switchTab('staff')}>
          Staff accounts
        </button>
        <button
          type="button"
          className={`tab${tab === 'requests' ? ' active' : ''}`}
          onClick={() => switchTab('requests')}
        >
          Change requests
        </button>
        <button type="button" className={`tab${tab === 'students' ? ' active' : ''}`} onClick={() => switchTab('students')}>
          Student access
        </button>
        <button type="button" className={`tab${tab === 'deleted' ? ' active' : ''}`} onClick={() => switchTab('deleted')}>
          Deleted accounts
        </button>
      </div>

      {tab === 'requests' ? (
        <ChangeRequestPanel />
      ) : (
        <>
      <ErrorBanner message={error} />
      {notice ? <div className="success-banner">{notice}</div> : null}

      <div className="filter-bar">
        <div className="search-box">
          <Icon name="search" size={16} />
          <input
            className="input"
            placeholder={
              tab === 'students' ? 'Search name or Student ID…' : 'Search name, Account ID or department…'
            }
            value={searchInput}
            onChange={(event) => setSearchInput(event.target.value)}
          />
        </div>
        {tab === 'staff' ? (
          <select
            className="select"
            value={role}
            onChange={(event) => {
              setRole(event.target.value);
              setPage(1);
            }}
          >
            <option value="">All staff roles</option>
            {ROLE_OPTIONS.map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        ) : null}
        {tab === 'students' ? (
          <select
            className="select"
            value={access}
            onChange={(event) => {
              setAccess(event.target.value);
              setPage(1);
            }}
          >
            <option value="">All access states</option>
            <option value="active">Active</option>
            <option value="grace">In grace period</option>
            <option value="expired">Expired</option>
            <option value="disabled">Disabled</option>
          </select>
        ) : null}
        {tab === 'staff' ? (
          <button className="btn" type="button" onClick={openCreate}>
            <Icon name="plus" size={16} /> Add staff account
          </button>
        ) : null}
        <button
          type="button"
          className="btn ghost small"
          onClick={resetFilters}
          disabled={activeFilters === 0}
          title={
            activeFilters
              ? `Reset ${activeFilters} filter${activeFilters === 1 ? '' : 's'}`
              : 'No filters applied'
          }
        >
          <Icon name="restore" size={14} /> Reset filters
        </button>
      </div>

      {loading ? (
        <EmptyState>Loading accounts…</EmptyState>
      ) : data.results.length === 0 ? (
        <EmptyState>
          {tab === 'deleted' ? 'No deleted accounts.' : 'No accounts match this filter.'}
        </EmptyState>
      ) : tab === 'students' ? (
        <DataTable
          minWidth={760}
          maxHeight="66vh"
          groupByDate={false}
          columns={[
            { key: 'student', label: 'Student' },
            { key: 'program', label: 'Program' },
            { key: 'enrollment', label: 'Enrollment' },
            { key: 'access', label: 'Access' },
          ]}
          rows={data.results}
          renderRow={(student) => {
            const tone = ACCESS_TONES[student.access_state] || ACCESS_TONES.active;
            return (
              <tr key={student.id} style={{ cursor: 'default' }}>
                <td>
                  <span className="person-name">
                    <strong>{student.full_name || student.username}</strong>
                  </span>
                  <span className="muted mono">{student.student_id}</span>
                </td>
                <td className="muted">
                  {student.program || '—'}
                  {student.year_level ? ` · ${student.year_level}` : ''}
                </td>
                <td>
                  <span className="muted">{student.enrollment_status_label || '—'}</span>
                  {student.status_effective_date ? (
                    <span className="muted cell-note">
                      Effective {formatDate(student.status_effective_date)}
                    </span>
                  ) : null}
                </td>
                <td>
                  <span className="pill" style={{ background: tone.bg, color: tone.fg }}>
                    {student.access_state}
                  </span>
                  <span className="muted cell-note">
                    {student.access_expires_at
                      ? `Expires ${formatDate(student.access_expires_at)}`
                      : 'No expiry'}
                  </span>
                </td>
              </tr>
            );
          }}
        />
      ) : (
        <DataTable
          minWidth={760}
          maxHeight="66vh"
          groupByDate={false}
          columns={[
            { key: 'person', label: 'Account' },
            { key: 'department', label: 'Department' },
            { key: 'status', label: 'Status' },
            { key: 'actions', label: '' },
          ]}
          rows={data.results}
          renderRow={(person) => (
            <tr key={person.id} style={{ cursor: 'default' }}>
              <td>
                <div className="person-cell">
                  <Avatar user={person} size={34} />
                  <span>
                    <span className="person-name">
                      <strong>{person.full_name || person.username}</strong>
                      {person.role === 'admin' ? <span className="role-tag">Admin</span> : null}
                    </span>
                    <span className="muted mono">{person.username}</span>
                    {person.is_deleted && person.deleted_at ? (
                      <span className="muted">Deleted {formatDate(person.deleted_at)}</span>
                    ) : person.position ? (
                      <span className="muted">{person.position}</span>
                    ) : null}
                  </span>
                </div>
              </td>
              <td className="muted">{person.department_name || person.department || '—'}</td>
              <td>
                <StatusPill person={person} />
                {person.is_pending && person.invitation ? (
                  <span className="muted tiny invitation-note">
                    {invitationStatus(person) === 'revoked'
                      ? 'Invitation cancelled — send a new one so they can set a password'
                      : person.invitation.expired
                        ? `Invitation expired ${formatDate(person.invitation.expires_at)}`
                        : person.invitation.sent_at
                          ? `Invitation sent ${formatDate(person.invitation.sent_at)} · expires ${formatDate(person.invitation.expires_at)}`
                          : 'Invitation not delivered — resend it'}
                  </span>
                ) : null}
                {person.must_change_password ? (
                  <span
                    className="pill pending-pill"
                    title="This account must choose a new password at its next sign-in."
                  >
                    Must change password
                  </span>
                ) : null}
                <span
                  className="muted last-login"
                  title={formatDateTimeFull(person.last_login, user?.time_zone)}
                >
                  {person.last_login ? (
                    <>
                      <span className="last-login-label">Last login</span>
                      <span>{formatDateTimeShort(person.last_login, user?.time_zone)}</span>
                    </>
                  ) : (
                    'Never signed in'
                  )}
                </span>
              </td>
              <td>
                <div className="row actions" style={{ gap: 5, justifyContent: 'flex-end' }}>
                  {tab === 'deleted' ? (
                    <button type="button" className="btn ghost small" onClick={() => restoreAccount(person)}>
                      <Icon name="restore" size={14} /> Restore
                    </button>
                  ) : (
                    <>
                      <button type="button" className="icon-btn" title="Edit account" onClick={() => openEdit(person)}>
                        <Icon name="edit" size={15} />
                      </button>
                      {person.is_pending ? (
                        invitationStatus(person) === 'pending' ? (
                          <>
                            <button
                              type="button"
                              className="btn small"
                              onClick={() => resendInvitation(person)}
                              disabled={busy}
                              title={
                                busy
                                  ? 'Finish the current account action first.'
                                  : 'Send a new invitation; the previous link stops working.'
                              }
                            >
                              Resend invite
                            </button>
                            <button
                              type="button"
                              className="btn ghost small"
                              onClick={() => cancelInvitation(person)}
                              disabled={busy}
                              title={
                                busy
                                  ? 'Finish the current account action first.'
                                  : 'Cancel the invitation and disable the pending account'
                              }
                            >
                              Cancel invite
                            </button>
                          </>
                        ) : (
                          // Expired or cancelled: there is no live link to
                          // resend or cancel, only a fresh invitation to issue.
                          <button
                            type="button"
                            className="btn small"
                            onClick={() => resendInvitation(person)}
                            disabled={busy}
                            title={
                              busy
                                ? 'Finish the current account action first.'
                                : 'Send a new invitation so this person can set a password.'
                            }
                          >
                            Send new invite
                          </button>
                        )
                      ) : (
                        <button type="button" className="btn ghost small" onClick={() => toggleActive(person)}>
                          {person.is_active ? 'Disable' : 'Enable'}
                        </button>
                      )}
                      <button type="button" className="icon-btn danger" title="Delete account" onClick={() => removeAccount(person)}>
                        <Icon name="trash" size={15} />
                      </button>
                    </>
                  )}
                </div>
              </td>
            </tr>
          )}
        />
      )}

      {!loading && data.results.length > 0 ? (
        <div className="pagination">
          <span>
            {data.count} account{data.count === 1 ? '' : 's'} · page {page} of {pages}
          </span>
          <button
            type="button"
            className="btn ghost small"
            disabled={page <= 1}
            onClick={() => setPage((value) => Math.max(value - 1, 1))}
          >
            Previous
          </button>
          <button
            type="button"
            className="btn ghost small"
            disabled={page >= pages}
            onClick={() => setPage((value) => value + 1)}
          >
            Next
          </button>
        </div>
      ) : null}

        </>
      )}

      {modal === 'create' ? (
        <Modal title="Add a staff account" onClose={() => setModal(null)}>
          <form onSubmit={createStaff} className="form-grid">
            <div className="field full">
              <label htmlFor="p-username">Account ID (optional)</label>
              <input
                id="p-username"
                className="input"
                value={form.username}
                onChange={(event) => setForm({ ...form, username: event.target.value })}
                placeholder="Leave blank to auto-generate"
              />
              <span className="muted tiny">
                The ID the staff member types at sign-in. Leave it blank and the server issues
                the next {accountIdShape(form.role)} Account ID.
              </span>
            </div>
            <div className="field full">
              <label htmlFor="p-name">Full name</label>
              <input
                id="p-name"
                className="input"
                value={form.full_name}
                onChange={(event) => setForm({ ...form, full_name: event.target.value })}
                placeholder="e.g. Maria Santos"
                required
              />
            </div>
            <div className="field">
              <label htmlFor="p-role">Role</label>
              <select
                id="p-role"
                className="select"
                value={form.role}
                onChange={(event) => setForm({ ...form, role: event.target.value })}
              >
                {ROLE_OPTIONS.map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            </div>
            <div className="field">
              <label htmlFor="p-dept">Department</label>
              <select
                id="p-dept"
                className="select"
                value={form.department}
                onChange={(event) => setForm({ ...form, department: event.target.value })}
              >
                <option value="">Choose an office</option>
                {offices.map((office) => (
                  <option key={office.code} value={office.code}>
                    {office.name}
                  </option>
                ))}
              </select>
              <span className="muted tiny">
                Personnel see only the reports routed to this office.
              </span>
            </div>
            <div className="field full">
              <label htmlFor="p-position">Position</label>
              <input
                id="p-position"
                className="input"
                value={form.position}
                onChange={(event) => setForm({ ...form, position: event.target.value })}
                placeholder="e.g. Guidance Counselor"
              />
            </div>
            <div className="field">
              <label htmlFor="p-email">Email address</label>
              <input
                id="p-email"
                className="input"
                type="email"
                value={form.contact_email}
                onChange={(event) => setForm({ ...form, contact_email: event.target.value })}
                placeholder="name@school.edu.ph"
                required
              />
              <span className="muted tiny">
                Required. The invitation goes here. Sign-in still uses the Account ID.
              </span>
            </div>
            <div className="field">
              <label htmlFor="p-number">Mobile number (optional)</label>
              <input
                id="p-number"
                className="input"
                type="tel"
                value={form.contact_number}
                onChange={(event) => setForm({ ...form, contact_number: event.target.value })}
                placeholder="+63 917 123 4567"
              />
            </div>
            <p className="muted tiny full" style={{ margin: 0 }}>
              The account stays inactive until the invitation is accepted. The staff member
              chooses their own password from the emailed link; you never see it.
            </p>
            <div className="full row" style={{ justifyContent: 'flex-end', gap: 8 }}>
              <button className="btn ghost" type="button" onClick={() => setModal(null)}>
                Cancel
              </button>
              <button className="btn" type="submit" disabled={busy}>
                Create account
              </button>
            </div>
          </form>
        </Modal>
      ) : null}

      {modal && modal !== 'create' && edit ? (
        <Modal title={`Edit ${modal.full_name || modal.username}`} onClose={() => setModal(null)}>
          <form onSubmit={saveEdit} className="form-grid">
            <div className="field full">
              <label>Account ID</label>
              <input className="input" value={modal.username} readOnly />
              <span className="muted tiny">Account IDs are reserved and cannot be reused.</span>
            </div>
            <div className="field full">
              <label htmlFor="e-name">Full name</label>
              <input
                id="e-name"
                className="input"
                value={edit.full_name}
                onChange={(event) => setEdit({ ...edit, full_name: event.target.value })}
                disabled={modal.id === user?.id}
              />
            </div>
            <div className="field">
              <label htmlFor="e-role">Role</label>
              <select
                id="e-role"
                className="select"
                value={edit.role}
                onChange={(event) => setEdit({ ...edit, role: event.target.value })}
                disabled={modal.id === user?.id}
              >
                {ROLE_OPTIONS.map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            </div>
            <div className="field">
              <label htmlFor="e-active">Sign-in</label>
              <select
                id="e-active"
                className="select"
                value={edit.is_active ? 'yes' : 'no'}
                onChange={(event) => setEdit({ ...edit, is_active: event.target.value === 'yes' })}
                disabled={modal.id === user?.id}
              >
                <option value="yes">Enabled</option>
                <option value="no">Disabled</option>
              </select>
            </div>
            <div className="field">
              <label htmlFor="e-dept">Department</label>
              <select
                id="e-dept"
                className="select"
                value={edit.department}
                onChange={(event) => setEdit({ ...edit, department: event.target.value })}
                disabled={modal.id === user?.id}
              >
                <option value="">No office</option>
                {edit.department && !offices.some((office) => office.code === edit.department) ? (
                  <option value={edit.department}>{edit.department}</option>
                ) : null}
                {offices.map((office) => (
                  <option key={office.code} value={office.code}>
                    {office.name}
                  </option>
                ))}
              </select>
              <span className="muted tiny">
                Changing it moves the person&apos;s case scope to the new office.
              </span>
            </div>
            <div className="field">
              <label htmlFor="e-position">Position</label>
              <input
                id="e-position"
                className="input"
                value={edit.position}
                onChange={(event) => setEdit({ ...edit, position: event.target.value })}
                disabled={modal.id === user?.id}
              />
            </div>
            <div className="field">
              <label htmlFor="e-email">Contact email</label>
              <input
                id="e-email"
                className="input"
                type="email"
                value={edit.contact_email}
                onChange={(event) => setEdit({ ...edit, contact_email: event.target.value })}
              />
            </div>
            <div className="field">
              <label htmlFor="e-number">Mobile number</label>
              <input
                id="e-number"
                className="input"
                type="tel"
                value={edit.contact_number}
                onChange={(event) => setEdit({ ...edit, contact_number: event.target.value })}
              />
            </div>

            {modal.id === user?.id ? (
              <p className="muted tiny full">
                This is your own account. Name, department and position are official records:
                submit a change request from your Account page and another administrator will
                review it. Role and sign-in state are likewise managed by someone else.
              </p>
            ) : null}
            <div className="full row" style={{ justifyContent: 'flex-end', gap: 8 }}>
              <button className="btn ghost" type="button" onClick={() => setModal(null)}>
                Cancel
              </button>
              <button className="btn" type="submit" disabled={busy}>
                Save changes
              </button>
            </div>
          </form>
        </Modal>
      ) : null}

      <ConfirmDialog
        open={Boolean(confirmAction)}
        title={confirmAction?.title || ''}
        message={confirmAction?.message || ''}
        confirmLabel={confirmAction?.confirmLabel || 'Confirm'}
        busy={confirmBusy}
        reasonLabel={confirmAction?.kind === 'delete' ? 'Reason (optional)' : ''}
        reasonPlaceholder={
          confirmAction?.kind === 'delete'
            ? 'For example: staff member has left the school.'
            : ''
        }
        onConfirm={(reason) => {
          if (confirmAction?.kind === 'delete') return runDeleteAccount(reason);
          if (confirmAction?.kind === 'toggle') return runToggleActive(confirmAction.person);
          if (confirmAction?.kind === 'invitation') return runCancelInvitation();
          return null;
        }}
        onCancel={() => (confirmBusy ? null : setConfirmAction(null))}
      />
    </>
  );
}
