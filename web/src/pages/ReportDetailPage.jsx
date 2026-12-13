import { useCallback, useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';

import { api, errorMessage } from '../api/client';
import { downloadAttachment } from '../api/download';
import { useAuth } from '../auth/AuthContext';
import EvidencePreview from '../components/EvidencePreview';
import ConfirmDialog from '../components/ConfirmDialog';
import Icon from '../components/Icon';
import { usePageChrome } from '../components/PageChrome';
import {
  EmptyState,
  ErrorBanner,
  PriorityPill,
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

const STATUS_TONE = {
  active: 'var(--status-resolved-bg)',
  pending: 'var(--status-review-bg)',
  declined: 'var(--status-closed-bg)',
};

export default function ReportDetailPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { user } = useAuth();
  const { setPageLabel } = usePageChrome();

  const [report, setReport] = useState(null);
  const [preview, setPreview] = useState(null);
  const [coordination, setCoordination] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState('');
  const [statusNote, setStatusNote] = useState('');
  const [confirmStatus, setConfirmStatus] = useState(false);
  const [priority, setPriority] = useState('normal');
  const [priorityReason, setPriorityReason] = useState('');
  const [inviteDepartment, setInviteDepartment] = useState('');
  const [inviteReason, setInviteReason] = useState('');

  const load = useCallback(async () => {
    const [detail, coordinationData] = await Promise.all([
      api(`/api/reports/staff/${id}/`),
      api(`/api/reports/staff/${id}/coordination/`),
    ]);
    if (detail.ok) {
      setReport(detail.data);
      setStatus(detail.data.status);
      setPriority(detail.data.priority || 'normal');
      setError('');
    } else {
      setError(errorMessage(detail.data, 'Could not open this report.'));
    }
    setCoordination(coordinationData.ok ? coordinationData.data : null);
    setLoading(false);
  }, [id]);

  useEffect(() => {
    load();
  }, [load]);

  // The topbar breadcrumb names the report by its real number, not its row id.
  useEffect(() => {
    if (report?.reference) setPageLabel(report.reference);
    return () => setPageLabel('');
  }, [report?.reference, setPageLabel]);

  const post = async (path, body, successMessage) => {
    setBusy(true);
    setError('');
    const result = await api(path, { method: 'POST', body });
    setBusy(false);
    if (result.ok) {
      setNotice(typeof successMessage === 'function' ? successMessage(result.data) : successMessage);
      await load();
    } else {
      setError(errorMessage(result.data, 'That action could not be completed.'));
    }
    return result;
  };

  const applyStatus = () =>
    post(
      `/api/reports/staff/${id}/status/`,
      { status, note: statusNote },
      (data) => `Status updated to ${data.status_label}.`,
    ).then((result) => {
      if (result.ok) setStatusNote('');
      return result;
    });

  const submitStatus = () => {
    // Resolved and closed both stop the conversation, so a mistake is hard to
    // undo. Ask before either is applied; ordinary progress states save at once.
    if (status === 'resolved' || status === 'closed') {
      setConfirmStatus(true);
      return;
    }
    applyStatus();
  };

  const confirmStatusChange = async () => {
    const result = await applyStatus();
    if (result.ok) setConfirmStatus(false);
  };

  const applyPriority = async () => {
    if (!priorityReason.trim()) {
      setError('Give a reason for the priority change.');
      return;
    }
    const result = await post(
      `/api/reports/staff/${id}/priority/`,
      { priority, reason: priorityReason.trim() },
      (data) => `Priority set to ${data.priority_label}.`,
    );
    if (result.ok) setPriorityReason('');
  };

  const requestCoordination = async () => {
    if (!inviteDepartment || !inviteReason.trim()) {
      setError('Choose an office and say why it needs to be involved.');
      return;
    }
    const result = await post(
      `/api/reports/staff/${id}/coordination/`,
      { department: inviteDepartment, reason: inviteReason.trim() },
      (data) => data.detail,
    );
    if (result.ok) {
      setInviteDepartment('');
      setInviteReason('');
    }
  };

  const decide = (row, action) =>
    post(
      `/api/reports/staff/coordination/${row.id}/${action}/`,
      {},
      (data) => data.detail,
    );

  if (loading) return <EmptyState>Loading report…</EmptyState>;
  if (!report) return <ErrorBanner message={error || 'Report not found.'} />;

  const canManage = Boolean(report.permissions?.can_update_status);
  const departments = report.departments || [];
  const activeOffices = departments.filter((row) => row.status === 'active');
  const myOffice = user?.department;
  const canRequest = Boolean(coordination?.can_request);
  const confidentialIdentity =
    report.report_type === 'confidential' && report.reporter?.name;

  return (
    <>
      <div className="row between" style={{ marginBottom: 14 }}>
        <button className="btn ghost small" type="button" onClick={() => navigate('/reports')}>
          <Icon name="chevron-left" size={14} /> Back to reports
        </button>
        <div className="row" style={{ gap: 8, flexWrap: 'wrap' }}>
          <button
            className="btn small"
            type="button"
            onClick={() => navigate(`/messages?report=${id}`)}
          >
            <Icon name="message" size={14} /> Open conversation
          </button>
          <TypePill type={report.report_type} />
          <PriorityPill priority={report.priority} label={report.priority_label} />
          <StatusPill status={report.status} label={report.status_label} />
        </div>
      </div>

      <ErrorBanner message={error} />
      {notice ? <div className="success-banner">{notice}</div> : null}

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
              {(report.categories || []).map((category) => category.name).join(' · ')}
            </p>

            {report.follow_up_of || report.follow_ups?.length ? (
              <div className="follow-links">
                {report.follow_up_of ? (
                  <button
                    type="button"
                    className="link-button"
                    onClick={() => navigate(`/reports/${report.follow_up_of.id}`)}
                  >
                    <Icon name="link" size={13} /> Follow-up of{' '}
                    {report.follow_up_of.reference} · {report.follow_up_of.title}
                  </button>
                ) : null}
                {(report.follow_ups || []).map((child) => (
                  <button
                    key={child.id}
                    type="button"
                    className="link-button"
                    onClick={() => navigate(`/reports/${child.id}`)}
                  >
                    <Icon name="link" size={13} /> Follow-up {child.reference} · {child.title}
                  </button>
                ))}
              </div>
            ) : null}
            <p style={{ fontSize: 14, lineHeight: 1.65, whiteSpace: 'pre-wrap' }}>
              {report.description}
            </p>

            {report.attachments?.length ? (
              <div className="attachments">
                {report.attachments.map((attachment) => (
                  <span className="attachment" key={attachment.id}>
                    <button
                      type="button"
                      className="attachment-open"
                      onClick={() => setPreview(attachment)}
                    >
                      <Icon name="eye" size={14} /> {attachment.original_name}
                    </button>
                    <button
                      type="button"
                      className="attachment-download"
                      title="Download"
                      aria-label={`Download ${attachment.original_name}`}
                      onClick={() => downloadAttachment(attachment.url, attachment.original_name)}
                    >
                      <Icon name="download" size={14} />
                    </button>
                  </span>
                ))}
              </div>
            ) : null}
          </section>

          <section className="card">
            <h2>Reporter</h2>
            <div className="row between">
              <strong>{report.reporter?.label}</strong>
              {confidentialIdentity ? (
                <span className="muted">
                  {report.reporter.student_id || 'Student ID withheld'}
                </span>
              ) : (
                <span className="muted">Identity withheld by design</span>
              )}
            </div>
            {report.report_type === 'anonymous' ? (
              <p className="muted" style={{ fontSize: 12, marginTop: 8 }}>
                This student chose to stay anonymous. No name, Account ID or student ID is
                available to any staff member or administrator, on any screen.
              </p>
            ) : !confidentialIdentity ? (
              <p className="muted" style={{ fontSize: 12, marginTop: 8 }}>
                {report.reporter?.note ||
                  'The student\u2019s name is shared with the office responsible for the case.'}
              </p>
            ) : null}

            {report.staff_involved ? (
              <div className="info-note" style={{ marginTop: 12 }}>
                <Icon name="alert" size={16} />
                <span>
                  The student reported that school personnel are involved. That is why this
                  case is handled by the Dean&apos;s Office.
                </span>
              </div>
            ) : null}
          </section>

          <section className="card">
            <h2>Offices on this case</h2>
            <p className="muted" style={{ fontSize: 12, marginBottom: 10 }}>
              {report.department_name} is responsible for this report. An office that accepts
              coordination can read the case and reply to the student; ownership stays with{' '}
              {report.department_name}.
            </p>

            <div className="stack">
              {departments.map((row) => (
                <div className="queue-row" key={row.id}>
                  <span className="queue-copy">
                    <strong>
                      {row.department_name}
                      {row.role === 'owner' ? ' · responsible office' : ''}
                    </strong>
                    <span className="muted tiny">
                      {row.status === 'pending'
                        ? `Invited by ${row.requested_by_name || 'the responsible office'}`
                        : row.status === 'declined'
                          ? `Declined${row.decision_note ? ` · ${row.decision_note}` : ''}`
                          : row.role === 'owner'
                            ? 'Receives and owns this case'
                            : 'Coordinating'}
                      {row.reason ? ` · ${row.reason}` : ''}
                    </span>
                  </span>
                  <span
                    className="pill"
                    style={{ background: STATUS_TONE[row.status], color: 'var(--brand-800)' }}
                  >
                    {row.status_label}
                  </span>
                  {row.can_decide ? (
                    <span className="row" style={{ gap: 6 }}>
                      <button
                        className="btn small"
                        type="button"
                        disabled={busy}
                        onClick={() => decide(row, 'accept')}
                        title={busy ? 'Waiting for the coordination decision…' : 'Accept coordination'}
                      >
                        Accept
                      </button>
                      <button
                        className="btn ghost small"
                        type="button"
                        disabled={busy}
                        onClick={() => decide(row, 'decline')}
                        title={busy ? 'Waiting for the coordination decision…' : 'Decline coordination'}
                      >
                        Decline
                      </button>
                    </span>
                  ) : null}
                </div>
              ))}
            </div>

            {canRequest ? (
              <div style={{ marginTop: 14, borderTop: '1px solid var(--lav-300)', paddingTop: 12 }}>
                <h3 style={{ fontSize: 14, marginBottom: 6 }}>Ask another office to coordinate</h3>
                <p className="muted tiny" style={{ marginBottom: 8 }}>
                  They gain access only after they accept. You stay responsible for the case.
                </p>
                <div className="form-grid">
                  <div className="field">
                    <label htmlFor="coordination-department">Office</label>
                    <select
                      id="coordination-department"
                      className="select"
                      value={inviteDepartment}
                      onChange={(event) => setInviteDepartment(event.target.value)}
                    >
                      <option value="">Choose an office</option>
                      {(coordination?.options || []).map((option) => (
                        <option key={option.code} value={option.code}>
                          {option.name}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="field full">
                    <label htmlFor="coordination-reason">Why is it needed?</label>
                    <input
                      id="coordination-reason"
                      className="input"
                      value={inviteReason}
                      onChange={(event) => setInviteReason(event.target.value)}
                      placeholder="e.g. Needs a counsellor to speak with the student"
                    />
                  </div>
                </div>
                <button
                  className="btn small"
                  type="button"
                  style={{ marginTop: 8 }}
                  disabled={busy || !inviteDepartment || !inviteReason.trim()}
                  onClick={requestCoordination}
                  title={
                    busy
                      ? 'Sending the request…'
                      : !inviteDepartment
                        ? 'Choose an office first.'
                        : !inviteReason.trim()
                          ? 'Explain why the office is needed.'
                          : 'Send the coordination request'
                  }
                >
                  Send coordination request
                </button>
                {coordination ? (
                  <p className="muted tiny" style={{ marginTop: 8 }}>
                    Active offices: {activeOffices.map((row) => row.department_name).join(', ')}
                  </p>
                ) : null}
              </div>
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
                        {' '}· {entry.changed_by || 'System'} · {formatDateTime(entry.created_at)}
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
          <section className="card case-card">
            <h2>Case management</h2>

            {canManage ? (
              <>
                <div className="case-section">
                  <div className="case-section-head">
                    <h3>Status</h3>
                    <span className="muted tiny">Keep the reporter&apos;s view up to date.</span>
                  </div>
                  <div className="field">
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
                  <div className="field" style={{ marginTop: 10 }}>
                    <label htmlFor="note">Note for the history (optional)</label>
                    <input
                      id="note"
                      className="input"
                      value={statusNote}
                      onChange={(event) => setStatusNote(event.target.value)}
                      placeholder="e.g. Spoke with the student"
                    />
                  </div>
                  <button
                    className="btn"
                    type="button"
                    onClick={submitStatus}
                    disabled={busy || status === report.status}
                    title={
                      busy
                        ? 'Saving the status…'
                        : status === report.status
                          ? 'This is already the current status.'
                          : 'Update the status'
                    }
                    style={{ marginTop: 10 }}
                  >
                    Update status
                  </button>
                </div>

                <div className="case-section">
                  <div className="case-section-head">
                    <h3>Priority</h3>
                    <span className="muted tiny">
                      Priority changes are recorded in the audit trail.
                    </span>
                  </div>
                  <div className="field">
                    <label htmlFor="priority">Priority</label>
                    <select
                      id="priority"
                      className="select"
                      value={priority}
                      onChange={(event) => setPriority(event.target.value)}
                    >
                      <option value="critical">Critical</option>
                      <option value="high">High</option>
                      <option value="normal">Normal</option>
                      <option value="low">Low</option>
                    </select>
                  </div>
                  <div className="field" style={{ marginTop: 10 }}>
                    <label htmlFor="priority-reason">Reason for priority change</label>
                    <input
                      id="priority-reason"
                      className="input"
                      value={priorityReason}
                      onChange={(event) => setPriorityReason(event.target.value)}
                      placeholder="Why is this the right priority?"
                    />
                  </div>
                  <button
                    className="btn"
                    type="button"
                    onClick={applyPriority}
                    disabled={busy || priority === report.priority}
                    title={
                      busy
                        ? 'Saving the priority…'
                        : priority === report.priority
                          ? 'This is already the current priority.'
                          : 'Apply the priority change'
                    }
                    style={{ marginTop: 10 }}
                  >
                    Update priority
                  </button>
                </div>
              </>
            ) : (
              <div className="info-note">
                <Icon name="lock" size={16} />
                <span>
                  {report.department_name} is responsible for this report, so only its
                  personnel (or an administrator) can change the status. Your office can read
                  the case and reply to the student.
                </span>
              </div>
            )}
          </section>

          <section className="card">
            <h2>Sources</h2>
            <div className="row between" style={{ marginBottom: 8 }}>
              <span className="muted tiny">Responsible office</span>
              <strong>{report.department_name}</strong>
            </div>
            <div className="row between" style={{ marginBottom: 8 }}>
              <span className="muted tiny">Tags</span>
              <strong style={{ textAlign: 'right' }}>
                {(report.categories || []).map((category) => category.name).join(', ')}
              </strong>
            </div>
            <div className="row between">
              <span className="muted tiny">Student reporting</span>
              <strong style={{ textTransform: 'capitalize' }}>{report.report_type}</strong>
            </div>
            {myOffice && myOffice === report.department ? (
              <p className="muted tiny" style={{ marginTop: 10 }}>
                This report was routed to your office automatically from the tags the student
                chose.
              </p>
            ) : null}
          </section>
        </div>
      </div>

      {preview ? (
        <EvidencePreview attachment={preview} onClose={() => setPreview(null)} />
      ) : null}

      <ConfirmDialog
        open={confirmStatus}
        title={status === 'closed' ? 'Close this report?' : 'Mark this report as resolved?'}
        message={`The conversation will be closed, and the student cannot reply until the report is reopened. ${
          statusNote.trim() ? `History note: “${statusNote.trim()}”.` : ''
        }`}
        confirmLabel={status === 'closed' ? 'Close report' : 'Mark resolved'}
        tone={status === 'closed' ? 'danger' : 'primary'}
        busy={busy}
        onConfirm={confirmStatusChange}
        onCancel={() => (busy ? null : setConfirmStatus(false))}
      />
    </>
  );
}
