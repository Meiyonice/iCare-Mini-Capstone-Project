import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';

import { api, errorMessage } from '../api/client';
import { useAuth } from '../auth/AuthContext';
import ConfirmDialog from '../components/ConfirmDialog';
import Icon from '../components/Icon';
import { usePageChrome } from '../components/PageChrome';
import { EmptyState, ErrorBanner, Modal, formatDateTime } from '../components/ui';

const AUDIENCE_OPTIONS = [
  ['students', 'Students'],
  ['staff', 'Department personnel'],
  ['administrators', 'Administrators'],
];

const KIND_OPTIONS = [
  ['notice', 'Announcement', 'An operational or school notice'],
  ['maintenance', 'Maintenance', 'Scheduled or emergency maintenance, or restoration'],
];

const BLANK = {
  title: '',
  body: '',
  audiences: [],
  kind: 'notice',
  maintenance_start: '',
  maintenance_expected_end: '',
  affected_services: '',
};

function toLocalInput(iso) {
  if (!iso) return '';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return '';
  const pad = (value) => String(value).padStart(2, '0');
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(
    date.getHours(),
  )}:${pad(date.getMinutes())}`;
}

function fromLocalInput(value) {
  if (!value) return null;
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? null : date.toISOString();
}

function payloadFrom(form) {
  return {
    title: form.title.trim(),
    body: form.body.trim(),
    audiences: form.audiences,
    kind: form.kind,
    affected_services: form.affected_services.trim(),
    maintenance_start: fromLocalInput(form.maintenance_start),
    maintenance_expected_end: fromLocalInput(form.maintenance_expected_end),
  };
}

/** Full text of one announcement, only if this account is in its audience. */
export default function AnnouncementDetailPage() {
  const { id } = useParams();
  const { isAdmin } = useAuth();
  const { setPageLabel } = usePageChrome();
  const [item, setItem] = useState(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [confirmRevoke, setConfirmRevoke] = useState(false);
  const [editOpen, setEditOpen] = useState(false);
  const [editForm, setEditForm] = useState(BLANK);
  // Personnel read announcements from their own inbox rather
  // than the administrator's management page.
  const backTo = isAdmin ? '/announcements' : '/notices';
  const backLabel = 'Back to announcements';

  useEffect(() => {
    let active = true;
    (async () => {
      setLoading(true);
      const result = await api(`/api/announcements/${id}/`);
      if (!active) return;
      if (result.ok) setItem(result.data);
      else setError(errorMessage(result.data, 'This announcement is not available.'));
      setLoading(false);
    })();
    return () => {
      active = false;
    };
  }, [id]);

  useEffect(() => {
    if (item?.title) setPageLabel(item.title);
    return () => setPageLabel('');
  }, [item?.title, setPageLabel]);

  // Archived and revoked notices are terminal in the list page, so the detail
  // page offers the same actions rather than a different set.
  const canManage = Boolean(isAdmin && item && !item.is_archived && !item.is_revoked);

  const revoke = async () => {
    setBusy(true);
    const result = await api(`/api/announcements/${id}/revoke/`, { method: 'POST' });
    setBusy(false);
    setConfirmRevoke(false);
    if (result.ok) {
      setItem(result.data);
      setError('');
    } else {
      setError(errorMessage(result.data, 'Could not revoke the announcement.'));
    }
  };

  const openEdit = () => {
    setEditForm({
      title: item.title,
      body: item.body,
      audiences: item.audiences || [],
      kind: item.kind,
      affected_services: item.affected_services || '',
      maintenance_start: toLocalInput(item.maintenance_start),
      maintenance_expected_end: toLocalInput(item.maintenance_expected_end),
    });
    setError('');
    setEditOpen(true);
  };

  const saveEdit = async (event) => {
    event.preventDefault();
    if (editForm.audiences.length === 0) {
      setError('Select at least one audience group.');
      return;
    }
    setBusy(true);
    const result = await api(`/api/announcements/${id}/`, {
      method: 'PATCH',
      body: payloadFrom(editForm),
    });
    setBusy(false);
    if (result.ok) {
      setEditOpen(false);
      setItem(result.data);
      setError('');
    } else {
      setError(errorMessage(result.data, 'Could not update the announcement.'));
    }
  };

  const toggleEditAudience = (value, checked) => {
    setEditForm({
      ...editForm,
      audiences: checked
        ? [...editForm.audiences, value]
        : editForm.audiences.filter((key) => key !== value),
    });
  };

  if (loading) return <EmptyState>Loading announcement…</EmptyState>;
  if (error && !item) {
    return (
      <>
        <ErrorBanner message={error || 'This announcement is not available.'} />
        <Link className="btn ghost small" to={backTo}>
          <Icon name="chevron-left" size={14} /> {backLabel}
        </Link>
      </>
    );
  }
  if (!item) return <EmptyState>This announcement is not available.</EmptyState>;

  const maintenance = item.kind === 'maintenance';

  return (
    <>
      <div className="row between" style={{ marginBottom: 12 }}>
        <Link className="btn ghost small" to={backTo}>
          <Icon name="chevron-left" size={14} /> {backLabel}
        </Link>
        <div className="row" style={{ gap: 8, alignItems: 'center' }}>
          {canManage ? (
            <>
              <button type="button" className="btn ghost small" onClick={openEdit}>
                <Icon name="edit" size={13} /> Edit
              </button>
              {item.can_revoke ? (
                <button
                  type="button"
                  className="btn danger small"
                  onClick={() => setConfirmRevoke(true)}
                  disabled={busy}
                >
                  Revoke
                </button>
              ) : null}
            </>
          ) : null}
          {item.is_revoked ? <span className="pill status-archived">Revoked</span> : null}
        </div>
      </div>

      {error ? <ErrorBanner message={error} /> : null}

      {item.is_revoked ? (
        <div className="info-note" style={{ marginBottom: 12 }}>
          <Icon name="lock" size={16} />
          <span>
            This announcement was revoked {formatDateTime(item.revoked_at)}
            {item.revoked_by_name ? ` by ${item.revoked_by_name}` : ''}. Recipients can no
            longer open it.
          </span>
        </div>
      ) : null}

      <article className={`card announcement-read${maintenance ? ' maintenance' : ''}`}>
        <div className="row between announcement-read-head">
          <span className={`pill announcement-kind${maintenance ? ' maintenance' : ''}`}>
            <Icon name={maintenance ? 'activity' : 'megaphone'} size={13} />
            {item.kind_label}
          </span>
          <span className="muted tiny">
            For {item.audience_label.toLowerCase()} · published{' '}
            {formatDateTime(item.published_at)}
          </span>
        </div>

        <h2>{item.title}</h2>
        <p className="muted tiny announcement-byline">
          Sent by {item.created_by_name || 'an administrator'}
          {item.updated_after_publish ? ` · updated ${formatDateTime(item.updated_at)}` : ''}
        </p>

        {maintenance ? (
          <dl className="detail-list announcement-window">
            <div>
              <dt>Starts</dt>
              <dd>{item.maintenance_start ? formatDateTime(item.maintenance_start) : 'Not specified'}</dd>
            </div>
            <div>
              <dt>Expected to finish</dt>
              <dd>
                {item.maintenance_expected_end
                  ? formatDateTime(item.maintenance_expected_end)
                  : 'Estimate not provided'}
              </dd>
            </div>
            <div>
              <dt>Affected services</dt>
              <dd>{item.affected_services || 'iCare'}</dd>
            </div>
          </dl>
        ) : null}

        <div className="announcement-body">{item.body}</div>

        {maintenance ? (
          <p className="muted tiny">
            Times are estimates and may change. This notice stays in your notifications so you
            can come back to it.
          </p>
        ) : null}
      </article>

      {editOpen ? (
        <Modal
          title="Edit announcement"
          onClose={() => setEditOpen(false)}
          dismissOnBackdrop={false}
        >
          <form onSubmit={saveEdit} className="form-grid">
            <div className="field full">
              <label htmlFor="edit-title">Title</label>
              <input
                id="edit-title"
                className="input"
                maxLength={160}
                value={editForm.title}
                onChange={(event) => setEditForm({ ...editForm, title: event.target.value })}
                required
              />
            </div>
            <div className="field full">
              <label htmlFor="edit-body">Message</label>
              <textarea
                id="edit-body"
                className="textarea"
                rows={6}
                value={editForm.body}
                onChange={(event) => setEditForm({ ...editForm, body: event.target.value })}
                required
              />
            </div>
            <div className="field full">
              <label>Audience</label>
              <div className="check-list">
                <label className="check-row check-all">
                  <input
                    type="checkbox"
                    checked={editForm.audiences.length === AUDIENCE_OPTIONS.length}
                    onChange={(event) =>
                      setEditForm({
                        ...editForm,
                        audiences: event.target.checked
                          ? AUDIENCE_OPTIONS.map(([value]) => value)
                          : [],
                      })
                    }
                  />
                  <span>
                    <strong>All groups</strong>
                  </span>
                </label>
                {AUDIENCE_OPTIONS.map(([value, label]) => (
                  <label key={value} className="check-row">
                    <input
                      type="checkbox"
                      checked={editForm.audiences.includes(value)}
                      onChange={(event) => toggleEditAudience(value, event.target.checked)}
                    />
                    <span>{label}</span>
                  </label>
                ))}
              </div>
              <span className="muted tiny">
                Select one or more groups.{' '}
                {editForm.audiences.length === AUDIENCE_OPTIONS.length
                  ? 'All users.'
                  : editForm.audiences.length
                    ? `${editForm.audiences.length} group(s) selected.`
                    : 'Select at least one group.'}
                {item.is_published
                  ? ' Changing the audience adds or removes recipients immediately.'
                  : ''}
              </span>
            </div>
            <div className="field">
              <label htmlFor="edit-kind">Type</label>
              <select
                id="edit-kind"
                className="select"
                value={editForm.kind}
                onChange={(event) => setEditForm({ ...editForm, kind: event.target.value })}
              >
                {KIND_OPTIONS.map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
              <span className="muted tiny">
                {KIND_OPTIONS.find(([value]) => value === editForm.kind)?.[2]}
              </span>
            </div>
            {editForm.kind === 'maintenance' ? (
              <>
                <div className="field">
                  <label htmlFor="edit-start">Maintenance starts</label>
                  <input
                    id="edit-start"
                    className="input"
                    type="datetime-local"
                    value={editForm.maintenance_start}
                    onChange={(event) =>
                      setEditForm({ ...editForm, maintenance_start: event.target.value })
                    }
                  />
                </div>
                <div className="field">
                  <label htmlFor="edit-end">Expected completion</label>
                  <input
                    id="edit-end"
                    className="input"
                    type="datetime-local"
                    value={editForm.maintenance_expected_end}
                    onChange={(event) =>
                      setEditForm({ ...editForm, maintenance_expected_end: event.target.value })
                    }
                  />
                  <span className="muted tiny">Shown as an estimate, never as a promise.</span>
                </div>
                <div className="field full">
                  <label htmlFor="edit-services">Affected services</label>
                  <input
                    id="edit-services"
                    className="input"
                    maxLength={200}
                    value={editForm.affected_services}
                    onChange={(event) =>
                      setEditForm({ ...editForm, affected_services: event.target.value })
                    }
                    placeholder="e.g. Report submission and sign-in"
                  />
                </div>
              </>
            ) : null}
            <p className="muted tiny full">
              Content edits do not notify recipients again. Changing the audience adds or
              removes recipients immediately.
            </p>
            {error ? <div className="full error-banner">{error}</div> : null}
            <div className="full row" style={{ justifyContent: 'flex-end', gap: 8 }}>
              <button type="button" className="btn ghost" onClick={() => setEditOpen(false)}>
                Cancel
              </button>
              <button type="submit" className="btn" disabled={busy}>
                {busy ? 'Saving…' : 'Save changes'}
              </button>
            </div>
          </form>
        </Modal>
      ) : null}

      <ConfirmDialog
        open={confirmRevoke}
        title="Revoke this announcement?"
        message={`Revoke “${item?.title || 'this announcement'}”? Recipients will no longer be able to open it.`}
        confirmLabel="Revoke"
        busy={busy}
        onConfirm={revoke}
        onCancel={() => (busy ? null : setConfirmRevoke(false))}
      />
    </>
  );
}
