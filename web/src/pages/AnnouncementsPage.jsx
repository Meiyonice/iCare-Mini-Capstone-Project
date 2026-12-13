import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';

import { api, errorMessage } from '../api/client';
import Icon from '../components/Icon';
import ConfirmDialog from '../components/ConfirmDialog';
import { EmptyState, ErrorBanner, Modal, formatDateTime } from '../components/ui';

const AUDIENCES = [
  ['students', 'Students'],
  ['staff', 'Department personnel'],
  ['administrators', 'Administrators'],
];

const AUDIENCE_KEYS = AUDIENCES.map(([value]) => value);

const KINDS = [
  ['notice', 'Announcement', 'An operational or school notice'],
  ['maintenance', 'Maintenance', 'Scheduled or emergency maintenance, or restoration'],
];

const BLANK = {
  title: '',
  body: '',
  audiences: AUDIENCE_KEYS,
  kind: 'notice',
  maintenance_start: '',
  maintenance_expected_end: '',
  affected_services: '',
};

const STATUS_TABS = [
  ['', 'Everything'],
  ['published', 'Published'],
  ['draft', 'Drafts'],
  ['archived', 'Archived'],
  ['revoked', 'Revoked'],
];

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

function audienceSummary(values) {
  const selected = AUDIENCES.filter(([key]) => values.includes(key));
  if (selected.length === 0) return 'No groups selected';
  if (selected.length === AUDIENCES.length) return 'All users';
  const labels = selected.map(([, label]) => label);
  if (labels.length === 1) return `${labels[0]} only`;
  const lowered = [labels[0], ...labels.slice(1).map((label) => label.toLowerCase())];
  return `${lowered.slice(0, -1).join(', ')} and ${lowered[lowered.length - 1]}`;
}

/**
 * Administrator announcements: compose, publish, correct, archive and revoke.
 * Delivery is handled by the API, which resolves the audience from roles.
 */
export default function AnnouncementsPage() {
  const [items, setItems] = useState([]);
  const [count, setCount] = useState(0);
  const [page, setPage] = useState(1);
  const [status, setStatus] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);
  const [modal, setModal] = useState(null); // 'create' | announcement
  const [confirmAction, setConfirmAction] = useState(null); // { kind, item }
  const [form, setForm] = useState(BLANK);
  const [editForm, setEditForm] = useState(BLANK);

  const load = useCallback(async () => {
    setLoading(true);
    const params = new URLSearchParams({ page: String(page) });
    if (status) params.set('status', status);
    const result = await api(`/api/announcements/?${params.toString()}`);
    if (result.ok) {
      setItems(result.data.results);
      setCount(result.data.count);
      setError('');
    } else {
      setError(errorMessage(result.data, 'Could not load announcements.'));
    }
    setLoading(false);
  }, [status, page]);

  useEffect(() => {
    load();
  }, [load]);

  // A different tab is a different list; starting on page 4 of the old one
  // would show an empty page.
  useEffect(() => {
    setPage(1);
  }, [status]);

  const openCreate = () => {
    setForm(BLANK);
    setError('');
    setNotice('');
    setModal('create');
  };

  const openEdit = (item) => {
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
    setModal(item);
  };

  const create = async (event, publishNow) => {
    event.preventDefault();
    if (form.audiences.length === 0) {
      setError('Select at least one audience group.');
      return;
    }
    setBusy(true);
    setError('');
    const result = await api('/api/announcements/', {
      method: 'POST',
      body: { ...payloadFrom(form), publish: publishNow },
    });
    setBusy(false);
    if (result.ok) {
      setModal(null);
      setForm(BLANK);
      const nextStatus = publishNow ? 'published' : 'draft';
      setNotice(
        publishNow
          ? `Published to ${result.data.audience_label.toLowerCase()}.`
          : 'Draft saved. Publish it when you are ready to notify recipients.',
      );
      // Changing the tab already reloads the list; reloading again here made two
      // identical requests for every new announcement.
      if (nextStatus === status) load();
      else setStatus(nextStatus);
    } else {
      setError(errorMessage(result.data, 'Could not save the announcement.'));
    }
  };

  const saveEdit = async (event) => {
    event.preventDefault();
    if (editForm.audiences.length === 0) {
      setError('Select at least one audience group.');
      return;
    }
    setBusy(true);
    setError('');
    const result = await api(`/api/announcements/${modal.id}/`, {
      method: 'PATCH',
      body: payloadFrom(editForm),
    });
    setBusy(false);
    if (result.ok) {
      setModal(null);
      setNotice('Announcement updated. Recipients can read the corrected text.');
      load();
    } else {
      setError(errorMessage(result.data, 'Could not update the announcement.'));
    }
  };

  const publishDraft = async (item) => {
    setBusy(true);
    const result = await api(`/api/announcements/${item.id}/publish/`, { method: 'POST' });
    setBusy(false);
    if (result.ok) {
      setNotice(`Published. ${result.data.recipient_count} account(s) notified.`);
      load();
    } else {
      setError(errorMessage(result.data, 'Could not publish the announcement.'));
    }
  };

  const archive = async (item) => {
    setBusy(true);
    const result = await api(`/api/announcements/${item.id}/archive/`, { method: 'POST' });
    setBusy(false);
    setConfirmAction(null);
    if (result.ok) {
      setNotice('Announcement archived. Its history is kept.');
      load();
    } else {
      setError(errorMessage(result.data, 'Could not archive the announcement.'));
    }
  };

  const revoke = async (item) => {
    setBusy(true);
    const result = await api(`/api/announcements/${item.id}/revoke/`, { method: 'POST' });
    setBusy(false);
    setConfirmAction(null);
    if (result.ok) {
      setNotice(
        `Announcement revoked. ${result.data.notifications_removed} notification(s) removed.`,
      );
      load();
    } else {
      setError(errorMessage(result.data, 'Could not revoke the announcement.'));
    }
  };

  const renderFields = (target, setTarget) => {
    const toggleAudience = (value, checked) => {
      const next = checked
        ? [...target.audiences, value]
        : target.audiences.filter((key) => key !== value);
      setTarget({ ...target, audiences: next });
    };
    const allSelected = AUDIENCE_KEYS.every((key) => target.audiences.includes(key));

    return (
      <>
        <div className="field full">
          <label htmlFor={`${target === form ? 'c' : 'e'}-title`}>Title</label>
          <input
            id={`${target === form ? 'c' : 'e'}-title`}
            className="input"
            maxLength={160}
            value={target.title}
            onChange={(event) => setTarget({ ...target, title: event.target.value })}
            required
          />
        </div>
        <div className="field full">
          <label htmlFor={`${target === form ? 'c' : 'e'}-body`}>Message</label>
          <textarea
            id={`${target === form ? 'c' : 'e'}-body`}
            className="textarea"
            rows={6}
            value={target.body}
            onChange={(event) => setTarget({ ...target, body: event.target.value })}
            required
          />
        </div>
        <div className="field full">
          <label>Audience</label>
          <div className="check-list">
            <label className="check-row check-all">
              <input
                type="checkbox"
                checked={allSelected}
                onChange={(event) =>
                  setTarget({
                    ...target,
                    audiences: event.target.checked ? [...AUDIENCE_KEYS] : [],
                  })
                }
              />
              <span>
                <strong>All groups</strong>
              </span>
            </label>
            {AUDIENCES.map(([value, label]) => (
              <label key={value} className="check-row">
                <input
                  type="checkbox"
                  checked={target.audiences.includes(value)}
                  onChange={(event) => toggleAudience(value, event.target.checked)}
                />
                <span>{label}</span>
              </label>
            ))}
          </div>
          <span className="muted tiny">
            Select one or more groups. {audienceSummary(target.audiences)}.
            {modal !== 'create'
              ? ' Changing the audience adds or removes recipients immediately.'
              : ''}
          </span>
        </div>
        <div className="field">
          <label htmlFor={`${target === form ? 'c' : 'e'}-kind`}>Type</label>
          <select
            id={`${target === form ? 'c' : 'e'}-kind`}
            className="select"
            value={target.kind}
            onChange={(event) => setTarget({ ...target, kind: event.target.value })}
          >
            {KINDS.map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
          <span className="muted tiny">
            {KINDS.find(([value]) => value === target.kind)?.[2]}
          </span>
        </div>
        {target.kind === 'maintenance' ? (
          <>
            <div className="field">
              <label htmlFor={`${target === form ? 'c' : 'e'}-start`}>Maintenance starts</label>
              <input
                id={`${target === form ? 'c' : 'e'}-start`}
                className="input"
                type="datetime-local"
                value={target.maintenance_start}
                onChange={(event) =>
                  setTarget({ ...target, maintenance_start: event.target.value })
                }
              />
            </div>
            <div className="field">
              <label htmlFor={`${target === form ? 'c' : 'e'}-end`}>
                Expected completion
              </label>
              <input
                id={`${target === form ? 'c' : 'e'}-end`}
                className="input"
                type="datetime-local"
                value={target.maintenance_expected_end}
                onChange={(event) =>
                  setTarget({ ...target, maintenance_expected_end: event.target.value })
                }
              />
              <span className="muted tiny">Shown as an estimate, never as a promise.</span>
            </div>
            <div className="field full">
              <label htmlFor={`${target === form ? 'c' : 'e'}-services`}>
                Affected services
              </label>
              <input
                id={`${target === form ? 'c' : 'e'}-services`}
                className="input"
                maxLength={200}
                value={target.affected_services}
                onChange={(event) =>
                  setTarget({ ...target, affected_services: event.target.value })
                }
                placeholder="e.g. Report submission and sign-in"
              />
            </div>
          </>
        ) : null}
      </>
    );
  };

  return (
    <>
      <div className="row between page-head">
        <p className="muted tiny">
          Announcements appear in each account’s notification bell. Recipients outside the
          selected groups cannot open them.
        </p>
        <button type="button" className="btn" onClick={openCreate}>
          <Icon name="megaphone" size={15} /> New announcement
        </button>
      </div>

      <ErrorBanner message={error} />
      {notice ? <div className="success-banner">{notice}</div> : null}

      <div className="tabs">
        {STATUS_TABS.map(([value, label]) => (
          <button
            key={value || 'everything'}
            type="button"
            className={`tab${status === value ? ' active' : ''}`}
            onClick={() => setStatus(value)}
          >
            {label}
          </button>
        ))}
      </div>

      {status === 'archived' ? (
        <p className="muted tiny page-intro">
          Archived notices leave every list but stay readable from the notification recipients
          already received. If a notice was sent in error, revoke it instead.
        </p>
      ) : null}

      {loading ? (
        <EmptyState>Loading announcements…</EmptyState>
      ) : items.length === 0 ? (
        <EmptyState>
          {status === 'draft'
            ? 'No drafts. Save one to prepare an announcement before sending it.'
            : status === 'archived'
              ? 'No archived announcements. Archiving retires a notice from lists while recipients can still open it.'
              : status === 'revoked'
                ? 'No revoked announcements.'
                : 'Nothing here yet. Compose an announcement to notify an audience.'}
        </EmptyState>
      ) : (
        <div className="announcement-list">
          {items.map((item) => (
            <article
              className={`card announcement-row${
                item.kind === 'maintenance' ? ' maintenance' : ''
              }`}
              key={item.id}
            >
              <div className="announcement-row-head">
                <div>
                  <span className={`pill announcement-kind${item.kind === 'maintenance' ? ' maintenance' : ''}`}>
                    {item.kind_label}
                  </span>
                  {!item.is_published ? (
                    <span className="pill status-draft">Draft</span>
                  ) : null}
                  {item.is_archived ? (
                    <span className="pill status-archived">Archived</span>
                  ) : null}
                  {item.is_revoked ? (
                    <span className="pill status-archived">Revoked</span>
                  ) : null}
                </div>
                <span className="muted tiny">
                  {item.is_published
                    ? `Published ${formatDateTime(item.published_at)}`
                    : `Created ${formatDateTime(item.created_at)}`}
                </span>
              </div>

              <Link className="announcement-title" to={`/announcements/${item.id}`}>
                {item.title}
              </Link>
              <p className="announcement-preview">{item.body}</p>

              <div className="announcement-row-foot">
                <span className="muted tiny">
                  {item.audience_label}
                  {item.recipient_count != null ? ` · ${item.recipient_count} account(s)` : ''}
                  {item.is_revoked && item.revoked_by_name
                    ? ` · revoked by ${item.revoked_by_name}`
                    : ''}
                </span>
                <div className="row" style={{ gap: 6 }}>
                  <Link className="btn ghost small" to={`/announcements/${item.id}`}>
                    View
                  </Link>
                  {!item.is_archived && !item.is_revoked ? (
                    <>
                      <button
                        type="button"
                        className="btn ghost small"
                        onClick={() => openEdit(item)}
                        disabled={busy}
                      >
                        Edit
                      </button>
                      <button
                        type="button"
                        className="btn ghost small"
                        onClick={() => setConfirmAction({ kind: 'archive', item })}
                        disabled={busy}
                      >
                        Archive
                      </button>
                    </>
                  ) : null}
                  {item.can_revoke ? (
                    <button
                      type="button"
                      className="btn danger small"
                      onClick={() => setConfirmAction({ kind: 'revoke', item })}
                      disabled={busy}
                    >
                      Revoke
                    </button>
                  ) : null}
                  {/* Publishing is the step the row exists for, so it closes the
                      row of actions on the right. */}
                  {!item.is_published ? (
                    <button
                      type="button"
                      className="btn small"
                      onClick={() => publishDraft(item)}
                      disabled={busy}
                    >
                      Publish
                    </button>
                  ) : null}
                </div>
              </div>
            </article>
          ))}
        </div>
      )}

      {count > 0 ? (
        <div className="pagination">
          <span>
            {count} announcement{count === 1 ? '' : 's'} · page {page} of{' '}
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

      {modal === 'create' ? (
        <Modal
          title="New announcement"
          onClose={() => setModal(null)}
          dismissOnBackdrop={false}
        >
          <form
            onSubmit={(event) => create(event, true)}
            className="form-grid"
            onKeyDown={(event) => {
              // Publishing notifies everyone in the audience, so Enter in a
              // text field must never be the trigger. The buttons below are
              // the only way to publish or save a draft.
              if (event.key === 'Enter' && event.target.tagName === 'INPUT') {
                event.preventDefault();
              }
            }}
          >
            {renderFields(form, setForm)}
            {error ? <div className="full error-banner">{error}</div> : null}
            <div className="full row between">
              <span className="muted tiny">
                Publishing notifies {audienceSummary(form.audiences).toLowerCase()}.
              </span>
              <div className="row" style={{ gap: 8 }}>
                <button
                  type="button"
                  className="btn ghost"
                  onClick={(event) => create(event, false)}
                  disabled={busy}
                >
                  Save draft
                </button>
                <button type="submit" className="btn" disabled={busy}>
                  {busy ? 'Publishing…' : 'Publish now'}
                </button>
              </div>
            </div>
          </form>
        </Modal>
      ) : null}

      {modal && modal !== 'create' ? (
        <Modal
          title="Edit announcement"
          onClose={() => setModal(null)}
          dismissOnBackdrop={false}
        >
          <form onSubmit={saveEdit} className="form-grid">
            {renderFields(editForm, setEditForm)}
            <p className="muted tiny full">
              Content edits do not notify recipients again. Changing the audience adds or
              removes recipients immediately.
            </p>
            {error ? <div className="full error-banner">{error}</div> : null}
            <div className="full row" style={{ justifyContent: 'flex-end', gap: 8 }}>
              <button type="button" className="btn ghost" onClick={() => setModal(null)}>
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
        open={Boolean(confirmAction)}
        title={confirmAction?.kind === 'archive' ? 'Archive this announcement?' : 'Revoke this announcement?'}
        message={
          confirmAction
            ? confirmAction.kind === 'archive'
              ? `Archive “${confirmAction.item.title}”? Recipients can still open it from the archive.`
              : `Revoke “${confirmAction.item.title}”? It disappears from recipients' notifications and they can no longer open it.`
            : ''
        }
        confirmLabel={confirmAction?.kind === 'archive' ? 'Archive' : 'Revoke'}
        tone={confirmAction?.kind === 'revoke' ? 'danger' : 'primary'}
        busy={busy}
        onConfirm={() =>
          confirmAction?.kind === 'archive'
            ? archive(confirmAction.item)
            : revoke(confirmAction.item)
        }
        onCancel={() => (busy ? null : setConfirmAction(null))}
      />
    </>
  );
}
