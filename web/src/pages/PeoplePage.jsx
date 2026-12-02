import { useCallback, useEffect, useState } from 'react';

import { api, errorMessage } from '../api/client';
import { useAuth } from '../auth/AuthContext';
import Avatar from '../components/Avatar';
import DataTable from '../components/DataTable';
import Icon from '../components/Icon';
import { EmptyState, ErrorBanner, Modal, formatDate } from '../components/ui';

const BLANK_STAFF = {
  username: '',
  full_name: '',
  password: '',
  role: 'personnel',
  department: '',
  position: '',
  contact_email: '',
  contact_number: '',
  safeguarding_approver: false,
  is_available: true,
};

const ROLE_OPTIONS = [
  ['personnel', 'Staff'],
  ['coordinator', 'Coordinator'],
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
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(null);

  const load = useCallback(async () => {
    setLoading(true);
    const result = await api(`/api/manage/change-requests/?status=${status}`);
    if (result.ok) {
      setRows(result.data.results);
      setError('');
    } else {
      setError(errorMessage(result.data, 'Could not load change requests.'));
    }
    setLoading(false);
  }, [status]);

  useEffect(() => {
    load();
  }, [load]);

  const decide = async (row, decision) => {
    const label = decision === 'approve' ? 'Approve' : 'Reject';
    if (!window.confirm(`${label} ${row.user_name}'s ${row.field_label.toLowerCase()} change?`)) {
      return;
    }
    const reason = window.prompt('Note for the requester (optional):') ?? '';
    setBusy(row.id);
    const result = await api(`/api/manage/change-requests/${row.id}/decision/`, {
      method: 'POST',
      body: { decision, reason },
    });
    setBusy(null);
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
                        onClick={() => decide(row, 'approve')}
                        disabled={busy === row.id}
                      >
                        <Icon name="check" size={14} /> Approve
                      </button>
                      <button
                        type="button"
                        className="btn ghost small"
                        onClick={() => decide(row, 'reject')}
                        disabled={busy === row.id}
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
    </>
  );
}

function accountIdShape(role) {
  const year = new Date().getFullYear();
  if (role === 'admin') return `ADM-${year}-###`;
  if (role === 'coordinator') return `CRD-${year}-###`;
  return `STF-${year}-####`;
}

const ACCESS_TONES = {
  active: { bg: 'var(--status-resolved-bg)', fg: 'var(--status-resolved-fg)' },
  grace: { bg: 'var(--status-review-bg)', fg: 'var(--status-review-fg)' },
  expired: { bg: 'var(--status-closed-bg)', fg: 'var(--status-closed-fg)' },
  disabled: { bg: 'var(--danger-bg)', fg: 'var(--danger)' },
};

function StatusPill({ person }) {
  if (person.is_deleted) {
    return (
      <span className="pill" style={{ background: 'var(--danger-bg)', color: 'var(--danger)' }}>
        Deleted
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
  const [modal, setModal] = useState(null);
  const [form, setForm] = useState(BLANK_STAFF);
  const [edit, setEdit] = useState(null);

  useEffect(() => {
    const timer = setTimeout(() => {
      setSearch(searchInput);
      setPage(1);
    }, 350);
    return () => clearTimeout(timer);
  }, [searchInput]);

  const load = useCallback(async () => {
    setLoading(true);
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
    } else {
      setError(errorMessage(result.data, 'Could not load accounts.'));
    }
    setLoading(false);
  }, [tab, role, search, access, page]);

  useEffect(() => {
    if (tab === 'requests') return;
    load();
  }, [load, tab]);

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
      safeguarding_approver: Boolean(person.safeguarding_approver),
      is_available: person.is_available !== false,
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
    if (result.ok) {
      setModal(null);
      setForm(BLANK_STAFF);
      setNotice(`${result.data.full_name} can now sign in with Account ID ${result.data.username}.`);
      load();
    } else {
      setError(errorMessage(result.data, 'Could not create the account.'));
    }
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
      if (edit.safeguarding_approver !== Boolean(modal.safeguarding_approver)) {
        payload.safeguarding_approver = edit.safeguarding_approver;
      }
      if (edit.is_available !== (modal.is_available !== false)) {
        payload.is_available = edit.is_available;
      }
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

  const toggleActive = async (person) => {
    const result = await api(`/api/manage/users/${person.id}/`, {
      method: 'PATCH',
      body: { is_active: !person.is_active },
    });
    if (result.ok) {
      setNotice(`${person.full_name} is now ${person.is_active ? 'disabled' : 'active'}.`);
      load();
    } else {
      setError(errorMessage(result.data, 'Could not update the account.'));
    }
  };

  const resetPassword = async (person) => {
    if (!window.confirm(`Reset the password for ${person.full_name}?`)) return;
    const result = await api(`/api/manage/users/${person.id}/reset-password/`, { method: 'POST' });
    if (result.ok) {
      setNotice(
        `Temporary password for ${person.username}: ${result.data.temporary_password} — the account must change it at next sign-in.`,
      );
    } else {
      setError(errorMessage(result.data, 'Could not reset the password.'));
    }
  };

  const removeAccount = async (person) => {
    if (!window.confirm(`Delete ${person.full_name}'s account? Their reports and history are kept.`)) return;
    const reason = window.prompt('Reason for deleting this account (optional):') ?? '';
    const result = await api(`/api/manage/users/${person.id}/`, { method: 'DELETE', body: { reason } });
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
      </div>

      {loading ? (
        <EmptyState>Loading accounts…</EmptyState>
      ) : data.results.length === 0 ? (
        <EmptyState>
          {tab === 'deleted' ? 'No deleted accounts.' : 'No accounts match this filter.'}
        </EmptyState>
      ) : tab === 'students' ? (
        <DataTable
          minWidth={920}
          maxHeight="66vh"
          groupByDate={false}
          columns={[
            { key: 'student_id', label: 'Student ID' },
            { key: 'name', label: 'Name' },
            { key: 'program', label: 'Program' },
            { key: 'enrollment', label: 'Enrollment' },
            { key: 'effective', label: 'Effective' },
            { key: 'access', label: 'Access' },
            { key: 'ends', label: 'Access ends' },
          ]}
          rows={data.results}
          renderRow={(student) => {
            const tone = ACCESS_TONES[student.access_state] || ACCESS_TONES.active;
            return (
              <tr key={student.id} style={{ cursor: 'default' }}>
                <td className="mono">{student.student_id}</td>
                <td>{student.full_name || student.username}</td>
                <td className="muted">
                  {student.program || '—'}
                  {student.year_level ? ` · ${student.year_level}` : ''}
                </td>
                <td className="muted">{student.enrollment_status_label || '—'}</td>
                <td className="muted">{formatDate(student.status_effective_date)}</td>
                <td>
                  <span className="pill" style={{ background: tone.bg, color: tone.fg }}>
                    {student.access_state}
                  </span>
                </td>
                <td className="muted">
                  {student.access_expires_at ? formatDate(student.access_expires_at) : 'No expiry'}
                </td>
              </tr>
            );
          }}
        />
      ) : (
        <DataTable
          minWidth={980}
          maxHeight="66vh"
          groupByDate={false}
          columns={[
            { key: 'person', label: 'Account' },
            { key: 'account_id', label: 'Account ID' },
            { key: 'role', label: 'Role' },
            { key: 'department', label: 'Department' },
            { key: 'status', label: 'Status' },
            { key: 'last_login', label: 'Last login' },
            { key: 'actions', label: '' },
          ]}
          rows={data.results}
          renderRow={(person) => (
            <tr key={person.id} style={{ cursor: 'default' }}>
              <td>
                <div className="person-cell">
                  <Avatar user={person} size={34} />
                  <span>
                    <strong>{person.full_name || person.username}</strong>
                    {person.is_deleted && person.deleted_at ? (
                      <span className="muted">Deleted {formatDate(person.deleted_at)}</span>
                    ) : person.position ? (
                      <span className="muted">{person.position}</span>
                    ) : null}
                  </span>
                </div>
              </td>
              <td className="mono">{person.username}</td>
              <td className="muted">{person.role_label}</td>
              <td className="muted">{person.department || '—'}</td>
              <td>
                <StatusPill person={person} />
                {person.must_change_password ? (
                  <span className="muted tiny"> · must change password</span>
                ) : null}
              </td>
              <td className="muted">{formatDate(person.last_login)}</td>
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
                      <button type="button" className="icon-btn" title="Reset password" onClick={() => resetPassword(person)}>
                        <Icon name="key" size={15} />
                      </button>
                      <button type="button" className="btn ghost small" onClick={() => toggleActive(person)}>
                        {person.is_active ? 'Disable' : 'Enable'}
                      </button>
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
                required
              />
            </div>
            <div className="field">
              <label htmlFor="p-role">Role</label>
              <select
                id="p-role"
                className="select"
                value={form.role}
                onChange={(event) => {
                  const nextRole = event.target.value;
                  setForm({
                    ...form,
                    role: nextRole,
                    safeguarding_approver:
                      nextRole === 'personnel' ? false : form.safeguarding_approver,
                  });
                }}
              >
                <option value="personnel">Staff</option>
                <option value="coordinator">Coordinator</option>
                <option value="admin">Administrator</option>
              </select>
            </div>
            <div className="field">
              <label htmlFor="p-dept">Department</label>
              <input
                id="p-dept"
                className="input"
                value={form.department}
                onChange={(event) => setForm({ ...form, department: event.target.value })}
              />
            </div>
            <div className="field full">
              <label htmlFor="p-position">Position</label>
              <input
                id="p-position"
                className="input"
                value={form.position}
                onChange={(event) => setForm({ ...form, position: event.target.value })}
              />
            </div>
            <div className="field">
              <label htmlFor="p-email">Contact email</label>
              <input
                id="p-email"
                className="input"
                type="email"
                value={form.contact_email}
                onChange={(event) => setForm({ ...form, contact_email: event.target.value })}
                placeholder="name@school.edu.ph"
              />
              <span className="muted tiny">
                Institutional address preferred. Sign-in still uses the Account ID.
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
            <div className="field full">
              <label className="login-check" style={{ fontWeight: 500 }}>
                <input
                  type="checkbox"
                  checked={form.safeguarding_approver}
                  onChange={(event) =>
                    setForm({ ...form, safeguarding_approver: event.target.checked })
                  }
                  disabled={form.role === 'personnel'}
                />
                <span>
                  Safeguarding approver — may approve anonymous identity disclosure requests
                </span>
              </label>
            </div>
            <div className="field full">
              <label htmlFor="p-password">Temporary password</label>
              <input
                id="p-password"
                className="input"
                type="password"
                value={form.password}
                onChange={(event) => setForm({ ...form, password: event.target.value })}
                required
                minLength={8}
              />
              <span className="muted tiny">The account must change this at first sign-in.</span>
            </div>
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
                onChange={(event) => {
                  const nextRole = event.target.value;
                  setEdit({
                    ...edit,
                    role: nextRole,
                    safeguarding_approver:
                      nextRole === 'personnel' ? false : edit.safeguarding_approver,
                  });
                }}
                disabled={modal.id === user?.id}
              >
                <option value="personnel">Staff</option>
                <option value="coordinator">Coordinator</option>
                <option value="admin">Administrator</option>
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
              <input
                id="e-dept"
                className="input"
                value={edit.department}
                onChange={(event) => setEdit({ ...edit, department: event.target.value })}
                disabled={modal.id === user?.id}
              />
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
            {modal.id !== user?.id ? (
              <>
                <div className="field full">
                  <label className="login-check" style={{ fontWeight: 500 }}>
                    <input
                      type="checkbox"
                      checked={edit.safeguarding_approver}
                      onChange={(event) =>
                        setEdit({ ...edit, safeguarding_approver: event.target.checked })
                      }
                      disabled={edit.role === 'personnel'}
                    />
                    <span>
                      Safeguarding approver — may approve anonymous identity disclosure requests
                    </span>
                  </label>
                </div>
                <div className="field full">
                  <label className="login-check" style={{ fontWeight: 500 }}>
                    <input
                      type="checkbox"
                      checked={edit.is_available}
                      onChange={(event) =>
                        setEdit({ ...edit, is_available: event.target.checked })
                      }
                    />
                    <span>Available for new assignment recommendations</span>
                  </label>
                </div>
              </>
            ) : null}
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
    </>
  );
}
