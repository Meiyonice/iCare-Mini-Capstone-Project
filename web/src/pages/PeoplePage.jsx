import { useCallback, useEffect, useState } from 'react';

import { api, errorMessage } from '../api/client';
import { EmptyState, ErrorBanner, Modal, formatDate } from '../components/ui';

const BLANK_FORM = {
  username: '',
  full_name: '',
  email: '',
  password: '',
  role: 'personnel',
  department: '',
  position: '',
};

const ACCESS_TONES = {
  active: { bg: 'var(--status-resolved-bg)', fg: 'var(--status-resolved-fg)' },
  grace: { bg: 'var(--status-review-bg)', fg: 'var(--status-review-fg)' },
  expired: { bg: 'var(--status-closed-bg)', fg: 'var(--status-closed-fg)' },
  disabled: { bg: 'var(--danger-bg)', fg: 'var(--danger)' },
};

export default function PeoplePage() {
  const [tab, setTab] = useState('personnel');
  const [staff, setStaff] = useState([]);
  const [students, setStudents] = useState([]);
  const [search, setSearch] = useState('');
  const [access, setAccess] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [modalOpen, setModalOpen] = useState(false);
  const [form, setForm] = useState(BLANK_FORM);
  const [busy, setBusy] = useState(false);

  const loadStaff = useCallback(async () => {
    setLoading(true);
    const params = new URLSearchParams();
    if (search) params.set('search', search);
    const result = await api(`/api/manage/users/?${params.toString()}`);
    if (result.ok) setStaff(result.data.results);
    else setError(errorMessage(result.data, 'Could not load accounts.'));
    setLoading(false);
  }, [search]);

  const loadStudents = useCallback(async () => {
    setLoading(true);
    const params = new URLSearchParams();
    if (search) params.set('search', search);
    if (access) params.set('access', access);
    const result = await api(`/api/manage/students/?${params.toString()}`);
    if (result.ok) setStudents(result.data.results);
    else setError(errorMessage(result.data, 'Could not load student access.'));
    setLoading(false);
  }, [search, access]);

  useEffect(() => {
    if (tab === 'personnel') loadStaff();
    else loadStudents();
  }, [tab, loadStaff, loadStudents]);

  const createPersonnel = async (event) => {
    event.preventDefault();
    setBusy(true);
    setError('');
    const result = await api('/api/manage/users/', { method: 'POST', body: form });
    setBusy(false);
    if (result.ok) {
      setModalOpen(false);
      setForm(BLANK_FORM);
      setNotice(`${result.data.full_name} can now sign in to the dashboard.`);
      loadStaff();
    } else {
      setError(errorMessage(result.data, 'Could not create the account.'));
    }
  };

  const toggleActive = async (person) => {
    const result = await api(`/api/manage/users/${person.id}/`, {
      method: 'PATCH',
      body: { is_active: !person.is_active },
    });
    if (result.ok) {
      setNotice(`${person.full_name} is now ${person.is_active ? 'disabled' : 'active'}.`);
      loadStaff();
    } else {
      setError(errorMessage(result.data, 'Could not update the account.'));
    }
  };

  return (
    <>
      <div className="tabs">
        <button
          type="button"
          className={`tab${tab === 'personnel' ? ' active' : ''}`}
          onClick={() => {
            setTab('personnel');
            setSearch('');
            setAccess('');
          }}
        >
          Personnel accounts
        </button>
        <button
          type="button"
          className={`tab${tab === 'students' ? ' active' : ''}`}
          onClick={() => {
            setTab('students');
            setSearch('');
            setAccess('');
          }}
        >
          Student access
        </button>
      </div>

      <ErrorBanner message={error} />
      {notice ? (
        <div className="error-banner" style={{ background: '#E6F4EC', color: '#2F6F5A' }}>
          {notice}
        </div>
      ) : null}

      <div className="filters">
        <input
          className="input"
          placeholder={tab === 'personnel' ? 'Search staff…' : 'Search name or student ID…'}
          value={search}
          onChange={(event) => setSearch(event.target.value)}
        />
        {tab === 'students' ? (
          <select
            className="select"
            value={access}
            onChange={(event) => setAccess(event.target.value)}
          >
            <option value="">All access states</option>
            <option value="active">Active</option>
            <option value="grace">In grace period</option>
            <option value="expired">Expired</option>
            <option value="disabled">Disabled</option>
          </select>
        ) : null}
        {tab === 'personnel' ? (
          <button className="btn" type="button" onClick={() => setModalOpen(true)}>
            + Add personnel
          </button>
        ) : null}
      </div>

      {loading ? (
        <EmptyState>Loading…</EmptyState>
      ) : tab === 'personnel' ? (
        staff.length === 0 ? (
          <EmptyState>No staff accounts yet.</EmptyState>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Username</th>
                  <th>Role</th>
                  <th>Department</th>
                  <th>Status</th>
                  <th>Last login</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {staff.map((person) => (
                  <tr key={person.id} style={{ cursor: 'default' }}>
                    <td>
                      <strong>{person.full_name || person.username}</strong>
                    </td>
                    <td className="muted">{person.username}</td>
                    <td className="muted">{person.role_label}</td>
                    <td className="muted">{person.department || '—'}</td>
                    <td>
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
                    </td>
                    <td className="muted">{formatDate(person.last_login)}</td>
                    <td>
                      <button
                        type="button"
                        className="btn ghost small"
                        onClick={() => toggleActive(person)}
                      >
                        {person.is_active ? 'Disable' : 'Enable'}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )
      ) : students.length === 0 ? (
        <EmptyState>No student accounts match this filter.</EmptyState>
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Student ID</th>
                <th>Name</th>
                <th>Program</th>
                <th>Enrollment</th>
                <th>Effective</th>
                <th>Access</th>
                <th>Access ends</th>
              </tr>
            </thead>
            <tbody>
              {students.map((student) => {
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
              })}
            </tbody>
          </table>
        </div>
      )}

      {modalOpen ? (
        <Modal title="Add a personnel account" onClose={() => setModalOpen(false)}>
          <form onSubmit={createPersonnel} className="form-grid">
            <div className="field full">
              <label htmlFor="p-username">Username</label>
              <input
                id="p-username"
                className="input"
                value={form.username}
                onChange={(event) => setForm({ ...form, username: event.target.value })}
                required
              />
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
                onChange={(event) => setForm({ ...form, role: event.target.value })}
              >
                <option value="personnel">School personnel</option>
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
            <div className="field full">
              <label htmlFor="p-email">Email (optional)</label>
              <input
                id="p-email"
                className="input"
                type="email"
                value={form.email}
                onChange={(event) => setForm({ ...form, email: event.target.value })}
              />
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
            </div>
            <div className="full row" style={{ justifyContent: 'flex-end', gap: 8 }}>
              <button
                className="btn ghost"
                type="button"
                onClick={() => setModalOpen(false)}
              >
                Cancel
              </button>
              <button className="btn" type="submit" disabled={busy}>
                Create account
              </button>
            </div>
          </form>
        </Modal>
      ) : null}
    </>
  );
}
