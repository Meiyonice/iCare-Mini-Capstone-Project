import { useCallback, useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';

import { api, errorMessage } from '../api/client';
import { downloadAttachment } from '../api/download';
import { useAuth } from '../auth/AuthContext';
import {
  EmptyState,
  ErrorBanner,
  StatusPill,
  TypePill,
  formatDate,
  formatDateTime,
} from '../components/ui';

const STATUSES = [
  ['submitted', 'Submitted'],
  ['under_review', 'In Review'],
  ['in_progress', 'In Progress'],
  ['awaiting_info', 'Awaiting Additional Information'],
  ['resolved', 'Resolved'],
  ['closed', 'Closed'],
];

export default function ReportDetailPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { isAdmin } = useAuth();

  const [report, setReport] = useState(null);
  const [messages, setMessages] = useState([]);
  const [personnel, setPersonnel] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [status, setStatus] = useState('');
  const [statusNote, setStatusNote] = useState('');
  const [assignee, setAssignee] = useState('');
  const [body, setBody] = useState('');
  const [internal, setInternal] = useState(false);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    const [detail, thread] = await Promise.all([
      api(`/api/reports/staff/${id}/`),
      api(`/api/reports/staff/${id}/messages/`),
    ]);
    if (detail.ok) {
      setReport(detail.data);
      setStatus(detail.data.status);
      setAssignee(detail.data.assigned_to ? String(detail.data.assigned_to) : '');
    } else {
      setError(errorMessage(detail.data, 'Could not open this report.'));
    }
    if (thread.ok) setMessages(thread.data);
    setLoading(false);
  }, [id]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    if (!isAdmin) return;
    (async () => {
      const result = await api('/api/manage/personnel/');
      if (result.ok) setPersonnel(result.data);
    })();
  }, [isAdmin]);

  const applyStatus = async () => {
    setBusy(true);
    setError('');
    const result = await api(`/api/reports/staff/${id}/status/`, {
      method: 'POST',
      body: { status, note: statusNote },
    });
    setBusy(false);
    if (result.ok) {
      setReport(result.data);
      setStatusNote('');
      setNotice(`Status updated to ${result.data.status_label}.`);
    } else {
      setError(errorMessage(result.data, 'Could not update the status.'));
    }
  };

  const applyAssignee = async () => {
    setBusy(true);
    setError('');
    const result = await api(`/api/reports/staff/${id}/assign/`, {
      method: 'POST',
      body: { assigned_to: assignee ? Number(assignee) : null },
    });
    setBusy(false);
    if (result.ok) {
      setReport(result.data);
      setAssignee(result.data.assigned_to ? String(result.data.assigned_to) : '');
      setNotice(
        result.data.assigned_to_name
          ? `Assigned to ${result.data.assigned_to_name}.`
          : 'Assignment cleared.',
      );
    } else {
      setError(errorMessage(result.data, 'Could not assign the report.'));
    }
  };

  const sendMessage = async () => {
    if (!body.trim()) return;
    setBusy(true);
    setError('');
    const result = await api(`/api/reports/staff/${id}/messages/`, {
      method: 'POST',
      body: { body: body.trim(), is_internal: internal },
    });
    setBusy(false);
    if (result.ok) {
      setMessages((current) => [...current, result.data]);
      setBody('');
      setInternal(false);
      load();
    } else {
      setError(errorMessage(result.data, 'Could not send the message.'));
    }
  };

  if (loading) return <EmptyState>Loading report…</EmptyState>;
  if (!report) return <ErrorBanner message={error || 'Report not found.'} />;

  const canManage =
    isAdmin || (report.assigned_to && report.assigned_to === personnel.find((p) => p.id === report.assigned_to)?.id);

  return (
    <>
      <div className="row between" style={{ marginBottom: 14 }}>
        <button className="btn ghost small" type="button" onClick={() => navigate('/reports')}>
          ← Back to reports
        </button>
        <div className="row">
          <TypePill type={report.report_type} />
          <StatusPill status={report.status} label={report.status_label} />
        </div>
      </div>

      <ErrorBanner message={error} />
      {notice ? (
        <div className="error-banner" style={{ background: '#E6F4EC', color: '#2F6F5A' }}>
          {notice}
        </div>
      ) : null}

      <div className="detail-grid">
        <div style={{ display: 'grid', gap: 16 }}>
          <section className="card">
            <div className="row between">
              <span className="mono" style={{ fontSize: 15 }}>
                {report.reference}
              </span>
              <span className="muted" style={{ fontSize: 12 }}>
                Received {formatDate(report.created_at)}
              </span>
            </div>
            <h2 style={{ fontSize: 19, marginTop: 10 }}>{report.title}</h2>
            <p className="muted" style={{ fontSize: 12, marginBottom: 14 }}>
              {report.category?.name}
            </p>
            <p style={{ fontSize: 14, lineHeight: 1.65, whiteSpace: 'pre-wrap' }}>
              {report.description}
            </p>

            {report.attachments?.length ? (
              <div className="attachments">
                {report.attachments.map((attachment) => (
                  <button
                    key={attachment.id}
                    type="button"
                    className="attachment"
                    onClick={() => downloadAttachment(attachment.url, attachment.original_name)}
                  >
                    📎 {attachment.original_name}
                  </button>
                ))}
              </div>
            ) : null}
          </section>

          <section className="card">
            <h2>Reporter</h2>
            <div className="row between">
              <strong>{report.reporter?.label}</strong>
              {report.report_type === 'confidential' && report.reporter?.student_id ? (
                <span className="muted">{report.reporter.student_id}</span>
              ) : (
                <span className="muted">Identity withheld by design</span>
              )}
            </div>
            {report.report_type === 'anonymous' ? (
              <p className="muted" style={{ fontSize: 12, marginTop: 8 }}>
                This student chose to stay anonymous. No name, username or student ID
                is available to personnel for this report.
              </p>
            ) : null}
          </section>

          <section className="card">
            <h2>Status history</h2>
            {report.status_history?.length ? (
              <div className="timeline">
                {report.status_history.map((entry, index) => (
                  <div className="timeline-item" key={`${entry.to_status}-${index}`}>
                    <span className="dot" />
                    <div>
                      <strong style={{ textTransform: 'capitalize' }}>
                        {entry.to_status.replace(/_/g, ' ')}
                      </strong>
                      <span className="muted">
                        {' '}
                        · {entry.changed_by || 'System'} · {formatDateTime(entry.created_at)}
                      </span>
                      {entry.note ? (
                        <div className="muted" style={{ fontSize: 12 }}>
                          {entry.note}
                        </div>
                      ) : null}
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <EmptyState>No status changes yet.</EmptyState>
            )}
          </section>
        </div>

        <div style={{ display: 'grid', gap: 16 }}>
          <section className="card">
            <h2>Manage</h2>

            <div className="field" style={{ marginBottom: 12 }}>
              <label htmlFor="status">Status</label>
              <select
                id="status"
                className="select"
                value={status}
                onChange={(event) => setStatus(event.target.value)}
              >
                {STATUSES.map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            </div>

            <div className="field" style={{ marginBottom: 12 }}>
              <label htmlFor="note">Note for the history (optional)</label>
              <input
                id="note"
                className="input"
                value={statusNote}
                onChange={(event) => setStatusNote(event.target.value)}
                placeholder="e.g. Forwarded to the Guidance Office"
              />
            </div>

            <button
              className="btn"
              type="button"
              onClick={applyStatus}
              disabled={busy || status === report.status}
            >
              Update status
            </button>

            {isAdmin ? (
              <>
                <hr style={{ border: 0, borderTop: '1px solid #eee6f8', margin: '18px 0' }} />
                <div className="field" style={{ marginBottom: 12 }}>
                  <label htmlFor="assignee">Assigned personnel</label>
                  <select
                    id="assignee"
                    className="select"
                    value={assignee}
                    onChange={(event) => setAssignee(event.target.value)}
                  >
                    <option value="">Unassigned</option>
                    {personnel.map((person) => (
                      <option key={person.id} value={person.id}>
                        {person.name} · {person.role_label}
                      </option>
                    ))}
                  </select>
                </div>
                <button className="btn ghost" type="button" onClick={applyAssignee} disabled={busy}>
                  Save assignment
                </button>
              </>
            ) : (
              <p className="muted" style={{ fontSize: 12, marginTop: 12 }}>
                {report.assigned_to_name
                  ? `Assigned to ${report.assigned_to_name}.`
                  : 'This report is unassigned — an administrator assigns reports.'}
              </p>
            )}

            {!canManage && !isAdmin ? (
              <p className="muted" style={{ fontSize: 12, marginTop: 10 }}>
                You can read this report, but only the assigned staff member or an
                administrator can change it.
              </p>
            ) : null}
          </section>

          <section className="card">
            <h2>Conversation</h2>
            <div className="thread">
              {messages.length === 0 ? (
                <EmptyState>No messages yet.</EmptyState>
              ) : (
                messages.map((message) => (
                  <div
                    key={message.id}
                    className={`bubble ${
                      message.is_internal
                        ? 'internal'
                        : message.sender_role === 'student'
                          ? 'student'
                          : 'staff'
                    }`}
                  >
                    <div style={{ fontSize: 11, opacity: 0.8 }}>
                      {message.is_internal ? 'Internal note' : message.sender_name}
                    </div>
                    {message.body}
                    <div className="meta">{formatDateTime(message.created_at)}</div>
                  </div>
                ))
              )}
            </div>

            <div className="field" style={{ marginTop: 12 }}>
              <textarea
                className="textarea"
                placeholder={
                  internal ? 'Internal note (never shown to the student)' : 'Reply to the student'
                }
                value={body}
                onChange={(event) => setBody(event.target.value)}
              />
            </div>

            <div className="row between" style={{ marginTop: 10 }}>
              <label className="row" style={{ fontSize: 12, cursor: 'pointer' }}>
                <input
                  type="checkbox"
                  checked={internal}
                  onChange={(event) => setInternal(event.target.checked)}
                />
                Internal note
              </label>
              <button className="btn" type="button" onClick={sendMessage} disabled={busy || !body.trim()}>
                {internal ? 'Save note' : 'Send reply'}
              </button>
            </div>
          </section>
        </div>
      </div>
    </>
  );
}
