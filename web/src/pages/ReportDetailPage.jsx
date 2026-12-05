import { useCallback, useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';

import { api, errorMessage } from '../api/client';
import { downloadAttachment } from '../api/download';
import { useAuth } from '../auth/AuthContext';
import Icon from '../components/Icon';
import {
  EmptyState,
  ErrorBanner,
  Modal,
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

export default function ReportDetailPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { isAdmin, isCoordinator, isApprover } = useAuth();
  const canTriage = isAdmin || isCoordinator;

  const [report, setReport] = useState(null);
  const [personnel, setPersonnel] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [status, setStatus] = useState('');
  const [statusNote, setStatusNote] = useState('');
  const [assignee, setAssignee] = useState('');
  const [reassignReason, setReassignReason] = useState('');
  const [priority, setPriority] = useState('normal');
  const [priorityReason, setPriorityReason] = useState('');
  const [recommendations, setRecommendations] = useState([]);
  const [involved, setInvolved] = useState([]);
  const [busy, setBusy] = useState(false);
  const [recipients, setRecipients] = useState([]);
  const [transferTo, setTransferTo] = useState('');
  const [transferReason, setTransferReason] = useState('');
  const [releaseReason, setReleaseReason] = useState('');
  const [releaseOpen, setReleaseOpen] = useState(false);
  const [assignmentHistory, setAssignmentHistory] = useState([]);
  const [disclosure, setDisclosure] = useState(null);
  const [disclosureReason, setDisclosureReason] = useState('');
  const [disclosureNote, setDisclosureNote] = useState('');
  const [identity, setIdentity] = useState(null);

  const load = useCallback(async () => {
    const [detail, history] = await Promise.all([
      api(`/api/reports/staff/${id}/`),
      api(`/api/reports/staff/${id}/assignment-history/`),
    ]);
    if (detail.ok) {
      setReport(detail.data);
      setStatus(detail.data.status);
      setPriority(detail.data.priority || 'normal');
      setAssignee(detail.data.assigned_to ? String(detail.data.assigned_to) : '');
      setInvolved((detail.data.involved_staff || []).map((person) => person.id));
      setError('');
    } else {
      setError(errorMessage(detail.data, 'Could not open this report.'));
    }
    setAssignmentHistory(history.ok ? history.data : []);
    setLoading(false);
  }, [id]);

  useEffect(() => {
    if (!report?.permissions?.can_request_transfer) return;
    (async () => {
      const result = await api(`/api/reports/staff/${id}/transfer-recipients/`);
      if (result.ok) setRecipients(result.data);
    })();
  }, [report?.permissions?.can_request_transfer, id]);

  const claimReport = async () => {
    setBusy(true);
    setError('');
    const result = await api(`/api/reports/staff/${id}/claim/`, { method: 'POST' });
    setBusy(false);
    if (result.ok) {
      setReport(result.data.report);
      setNotice(result.data.detail);
      await load();
    } else if (result.status === 409) {
      setError(result.data?.detail || 'Another person has already claimed this report.');
      await load();
    } else {
      setError(errorMessage(result.data, 'Could not claim this report.'));
    }
  };

  const releaseReport = async () => {
    if (!releaseReason.trim()) {
      setError('Give a reason for releasing this report.');
      return;
    }
    setBusy(true);
    setError('');
    const result = await api(`/api/reports/staff/${id}/release/`, {
      method: 'POST',
      body: { reason: releaseReason.trim() },
    });
    setBusy(false);
    if (result.ok) {
      setReport(result.data.report);
      setReleaseOpen(false);
      setReleaseReason('');
      setNotice(result.data.detail);
      await load();
    } else {
      setError(errorMessage(result.data, 'Could not release this report.'));
    }
  };

  const requestTransfer = async () => {
    if (!transferTo) {
      setError('Choose who should take this report.');
      return;
    }
    setBusy(true);
    setError('');
    const result = await api(`/api/reports/staff/${id}/transfer/`, {
      method: 'POST',
      body: { to_user: Number(transferTo), reason: transferReason.trim() },
    });
    setBusy(false);
    if (result.ok) {
      setTransferTo('');
      setTransferReason('');
      setNotice(result.data.detail);
      await load();
    } else {
      setError(errorMessage(result.data, 'Could not send the transfer request.'));
    }
  };

  const decideTransfer = async (transferId, action) => {
    setBusy(true);
    setError('');
    const result = await api(`/api/reports/staff/transfers/${transferId}/${action}/`, {
      method: 'POST',
      body: {},
    });
    setBusy(false);
    if (result.ok) {
      setNotice(result.data.detail);
    } else {
      setError(errorMessage(result.data, `Could not ${action} the transfer.`));
    }
    await load();
  };

  const cancelTransfer = async (transferId) => {
    setBusy(true);
    setError('');
    const result = await api(`/api/reports/staff/transfers/${transferId}/cancel/`, {
      method: 'POST',
      body: {},
    });
    setBusy(false);
    if (result.ok) {
      setNotice(result.data.detail);
      await load();
    } else {
      setError(errorMessage(result.data, 'Could not cancel the transfer.'));
    }
  };

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    if (!canTriage) return;
    (async () => {
      const [people, recs] = await Promise.all([
        api('/api/manage/personnel/'),
        api(`/api/reports/staff/${id}/recommendations/`),
      ]);
      if (people.ok) setPersonnel(people.data);
      if (recs.ok) setRecommendations(recs.data.recommendations || []);
    })();
  }, [canTriage, id]);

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

  const applyAssignee = async (overrideId) => {
    const nextId = overrideId !== undefined ? String(overrideId) : assignee;
    setBusy(true);
    setError('');
    const result = await api(`/api/reports/staff/${id}/assign/`, {
      method: 'POST',
      body: {
        assigned_to: nextId ? Number(nextId) : null,
        reason: reassignReason,
      },
    });
    setBusy(false);
    if (result.ok) {
      setReport(result.data);
      setAssignee(result.data.assigned_to ? String(result.data.assigned_to) : '');
      setReassignReason('');
      setNotice(
        result.data.assigned_to_name
          ? `Assigned to ${result.data.assigned_to_name}.`
          : 'Assignment cleared.',
      );
    } else {
      setError(errorMessage(result.data, 'Could not assign the report.'));
    }
  };

  const applyPriority = async () => {
    if (!priorityReason.trim()) {
      setError('Give a reason for the priority change.');
      return;
    }
    setBusy(true);
    setError('');
    const result = await api(`/api/reports/staff/${id}/priority/`, {
      method: 'POST',
      body: { priority, reason: priorityReason.trim() },
    });
    setBusy(false);
    if (result.ok) {
      setReport(result.data);
      setPriority(result.data.priority);
      setPriorityReason('');
      setNotice(`Priority set to ${result.data.priority_label}.`);
    } else {
      setError(errorMessage(result.data, 'Could not change the priority.'));
    }
  };

  const acknowledge = async () => {
    setBusy(true);
    setError('');
    const result = await api(`/api/reports/staff/${id}/acknowledge/`, { method: 'POST' });
    setBusy(false);
    if (result.ok) {
      setReport(result.data);
      setNotice('You acknowledged this report.');
    } else {
      setError(errorMessage(result.data, 'Could not acknowledge the report.'));
    }
  };

  useEffect(() => {
    if (!isApprover || !report || report.report_type !== 'anonymous') return;
    (async () => {
      const result = await api(`/api/disclosure/report/${id}/`);
      if (result.ok) setDisclosure(result.data);
    })();
  }, [isApprover, report?.report_type, id]);

  const requestDisclosure = async () => {
    if (!disclosureReason.trim()) {
      setError('Describe why the reporter’s identity is needed.');
      return;
    }
    setBusy(true);
    setError('');
    const result = await api('/api/disclosure/requests/', {
      method: 'POST',
      body: { report: Number(id), reason: disclosureReason.trim() },
    });
    setBusy(false);
    if (result.ok) {
      setDisclosureReason('');
      setNotice('Disclosure request sent to the other safeguarding approver.');
      const refreshed = await api(`/api/disclosure/report/${id}/`);
      if (refreshed.ok) setDisclosure(refreshed.data);
    } else {
      setError(errorMessage(result.data, 'Could not request disclosure.'));
    }
  };

  const decideDisclosure = async (requestId, action) => {
    setBusy(true);
    setError('');
    const result = await api(`/api/disclosure/requests/${requestId}/${action}/`, {
      method: 'POST',
      body: { note: disclosureNote.trim() },
    });
    setBusy(false);
    if (result.ok) {
      setDisclosureNote('');
      setNotice(action === 'approve' ? 'Disclosure approved.' : 'Disclosure denied.');
      const refreshed = await api(`/api/disclosure/report/${id}/`);
      if (refreshed.ok) setDisclosure(refreshed.data);
    } else {
      setError(errorMessage(result.data, `Could not ${action} the request.`));
    }
  };

  const revealIdentity = async (requestId) => {
    setBusy(true);
    setError('');
    const result = await api(`/api/disclosure/requests/${requestId}/identity/`, {
      method: 'POST',
    });
    setBusy(false);
    if (result.ok) {
      setIdentity(result.data);
      const refreshed = await api(`/api/disclosure/report/${id}/`);
      if (refreshed.ok) setDisclosure(refreshed.data);
    } else {
      setError(errorMessage(result.data, 'Could not reveal the identity.'));
    }
  };

  const revokeDisclosure = async (requestId) => {
    const reason = window.prompt('Why is this disclosure being revoked?');
    if (!reason) return;
    setBusy(true);
    setError('');
    const result = await api(`/api/disclosure/requests/${requestId}/revoke/`, {
      method: 'POST',
      body: { reason },
    });
    setBusy(false);
    if (result.ok) {
      setNotice('Disclosure revoked. Access closes immediately.');
      const refreshed = await api(`/api/disclosure/report/${id}/`);
      if (refreshed.ok) setDisclosure(refreshed.data);
    } else {
      setError(errorMessage(result.data, 'Could not revoke the disclosure.'));
    }
  };

  const saveInvolved = async () => {
    setBusy(true);
    setError('');
    const result = await api(`/api/reports/staff/${id}/involved/`, {
      method: 'POST',
      body: { involved_staff: involved },
    });
    setBusy(false);
    if (result.ok) {
      setReport(result.data);
      setNotice('People involved were updated. Named staff can no longer open this report.');
    } else {
      setError(errorMessage(result.data, 'Could not update the people involved.'));
    }
  };

  if (loading) return <EmptyState>Loading report…</EmptyState>;
  if (!report) return <ErrorBanner message={error || 'Report not found.'} />;

  const canManage = Boolean(report.can_manage);
  const confidentialIdentity = report.report_type === 'confidential' && report.reporter?.name;
  const currentAssigneeId = report.assigned_to ? String(report.assigned_to) : '';
  const assignableRecommendations = recommendations.filter(
    (person) => String(person.id) !== currentAssigneeId,
  );
  const conflictPeople = personnel.filter(
    (person) => String(person.id) !== currentAssigneeId,
  );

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

      {report.can_acknowledge ? (
        <div className="info-note" style={{ marginBottom: 14 }}>
          <Icon name="alert" size={16} />
          <span style={{ flex: 1 }}>
            You have not acknowledged this assignment yet. Acknowledge it so the coordinator
            knows you have picked it up.
          </span>
          <button className="btn small" type="button" onClick={acknowledge} disabled={busy}>
            Acknowledge
          </button>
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
                    <Icon name="download" size={14} /> {attachment.original_name}
                  </button>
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
                shown to staff, except through a logged, two-person safeguarding disclosure.
              </p>
            ) : !confidentialIdentity ? (
              <p className="muted" style={{ fontSize: 12, marginTop: 8 }}>
                {report.reporter?.note ||
                  'The student\u2019s name is revealed once the report is assigned to a case handler.'}
              </p>
            ) : null}
          </section>

          {report.report_type === 'anonymous' && isApprover ? (
            <section className="card">
              <h2>Identity disclosure</h2>
              <p className="muted" style={{ fontSize: 12, marginBottom: 10 }}>
                A second safeguarding approver must approve a request before the reporter’s
                identity is shown. Access is time-limited, revocable and logged.
              </p>

              {!disclosure ? (
                <p className="muted tiny">Loading disclosure status…</p>
              ) : (
                <>
                  {disclosure.active_request ? (
                    <div className="card" style={{ background: 'var(--lav-100)', border: 0 }}>
                      <strong>Disclosure active</strong>
                      <p className="muted tiny" style={{ marginTop: 4 }}>
                        Approved by {disclosure.active_request.decided_by_name} · access until{' '}
                        {formatDateTime(disclosure.active_request.access_expires_at)}
                      </p>
                      <p className="muted tiny">
                        {disclosure.active_request.access_log_count} reveal
                        {disclosure.active_request.access_log_count === 1 ? '' : 's'} recorded.
                      </p>
                      <div className="row" style={{ gap: 8, marginTop: 8, flexWrap: 'wrap' }}>
                        {disclosure.active_request.can_view_identity ? (
                          <button
                            className="btn"
                            type="button"
                            disabled={busy}
                            onClick={() => revealIdentity(disclosure.active_request.id)}
                          >
                            <Icon name="eye" size={14} /> Reveal identity
                          </button>
                        ) : null}
                        {disclosure.active_request.can_revoke ? (
                          <button
                            className="btn ghost"
                            type="button"
                            disabled={busy}
                            onClick={() => revokeDisclosure(disclosure.active_request.id)}
                          >
                            Revoke access
                          </button>
                        ) : null}
                      </div>
                    </div>
                  ) : disclosure.pending_request ? (
                    <div className="card" style={{ background: 'var(--status-review-bg)', border: 0 }}>
                      <strong>Awaiting a second approver</strong>
                      <p className="muted tiny" style={{ marginTop: 4 }}>
                        {disclosure.pending_request.requested_by_name}:{' '}
                        {disclosure.pending_request.reason}
                      </p>
                      {disclosure.pending_request.can_decide ? (
                        <>
                          <div className="field" style={{ marginTop: 8 }}>
                            <label htmlFor="disclosure-note">Decision note (optional)</label>
                            <input
                              id="disclosure-note"
                              className="input"
                              value={disclosureNote}
                              onChange={(event) => setDisclosureNote(event.target.value)}
                            />
                          </div>
                          <div className="row" style={{ gap: 8, marginTop: 8 }}>
                            <button
                              className="btn"
                              type="button"
                              disabled={busy}
                              onClick={() =>
                                decideDisclosure(disclosure.pending_request.id, 'approve')
                              }
                            >
                              Approve
                            </button>
                            <button
                              className="btn ghost"
                              type="button"
                              disabled={busy}
                              onClick={() => decideDisclosure(disclosure.pending_request.id, 'deny')}
                            >
                              Deny
                            </button>
                          </div>
                        </>
                      ) : (
                        <p className="muted tiny" style={{ marginTop: 6 }}>
                          You requested this disclosure, so another approver must decide it.
                        </p>
                      )}
                    </div>
                  ) : disclosure.can_request ? (
                    <>
                      <div className="field">
                        <label htmlFor="disclosure-reason">
                          Why is the reporter’s identity needed?
                        </label>
                        <textarea
                          id="disclosure-reason"
                          className="input"
                          rows={3}
                          value={disclosureReason}
                          onChange={(event) => setDisclosureReason(event.target.value)}
                          placeholder="Describe the safeguarding risk and the action that requires identity."
                        />
                      </div>
                      <button
                        className="btn"
                        type="button"
                        disabled={busy}
                        onClick={requestDisclosure}
                        style={{ marginTop: 10 }}
                      >
                        Request disclosure
                      </button>
                    </>
                  ) : (
                    <p className="muted tiny">
                      You cannot request disclosure for this report.
                    </p>
                  )}

                  {disclosure.requests?.length ? (
                    <>
                      <hr className="divider" />
                      <label>Disclosure history</label>
                      <div className="stack" style={{ marginTop: 8 }}>
                        {disclosure.requests.map((entry) => (
                          <div className="queue-row" key={entry.id}>
                            <span className="queue-copy">
                              <strong>
                                {entry.requested_by_name} → {entry.status_label}
                              </strong>
                              <span className="muted tiny">
                                {formatDateTime(entry.created_at)}
                                {entry.decided_by_name ? ` · decided by ${entry.decided_by_name}` : ''}
                              </span>
                            </span>
                          </div>
                        ))}
                      </div>
                    </>
                  ) : null}
                </>
              )}
            </section>
          ) : null}

          {report.involved_staff?.length ? (
            <section className="card">
              <h2>People involved</h2>
              <p className="muted" style={{ fontSize: 12, marginBottom: 10 }}>
                These staff members are named in the report and are excluded from it, even as
                administrators.
              </p>
              <div className="chip-list">
                {report.involved_staff.map((person) => (
                  <span className="person-chip" key={person.id}>
                    <strong>{person.full_name}</strong>
                    <span>
                      Account ID {person.username} · {person.role || person.position || 'Staff'}
                    </span>
                  </span>
                ))}
              </div>
            </section>
          ) : null}

          <section className="card">
            <h2>Assignment history</h2>
            {assignmentHistory.length === 0 ? (
              <EmptyState>
                This report has never been assigned. It entered the shared pool when it was
                submitted.
              </EmptyState>
            ) : (
              <div className="timeline">
                {assignmentHistory.map((entry) => (
                  <div className="timeline-item" key={entry.id}>
                    <span className="dot" />
                    <div>
                      <strong>
                        {entry.action_label} · {entry.from_user_name || 'Unassigned'} →{' '}
                        {entry.to_user_name || 'Unassigned'}
                      </strong>
                      <span className="muted">
                        {' '}· {entry.assigned_by_name || 'system'} ·{' '}
                        {formatDateTime(entry.created_at)}
                        {entry.is_current ? ' · current' : ''}
                      </span>
                      {entry.reason ? (
                        <div className="muted" style={{ fontSize: 12 }}>
                          {entry.reason}
                        </div>
                      ) : null}
                      {entry.end_reason ? (
                        <div className="muted tiny">Ended: {entry.end_reason}</div>
                      ) : null}
                    </div>
                  </div>
                ))}
              </div>
            )}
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
          <section className="card">
            <h2>Assignment</h2>
            <div className="row between" style={{ marginBottom: 8 }}>
              <span className="muted tiny">Current handler</span>
              <strong>{report.assigned_to_name || 'Nobody yet'}</strong>
            </div>
            <div className="row between" style={{ marginBottom: 10 }}>
              <span className="muted tiny">Assignment state</span>
              <span className="pill" style={{ background: 'var(--lav-100)', color: 'var(--brand-700)' }}>
                {report.assignment_status_label}
              </span>
            </div>

            {report.pending_transfer ? (
              <div className="card" style={{ background: 'var(--status-review-bg)', border: 0 }}>
                <strong>
                  {report.pending_transfer.can_accept || report.pending_transfer.can_decline
                    ? 'Report offered to you'
                    : 'Transfer awaiting an answer'}
                </strong>
                <p className="muted tiny" style={{ marginTop: 4 }}>
                  {report.pending_transfer.from_user_name} → {report.pending_transfer.to_user_name}
                </p>
                <p className="muted tiny">{report.pending_transfer.reason}</p>
                <p className="muted tiny">
                  {report.pending_transfer.can_accept || report.pending_transfer.can_decline
                    ? 'Nothing moves until you answer. Accepting re-checks that you may still take this report.'
                    : 'You stay assigned until it is accepted or declined.'}
                </p>
                <div className="row" style={{ gap: 6, marginTop: 8 }}>
                  {report.pending_transfer.can_accept ? (
                    <button
                      className="btn small"
                      type="button"
                      disabled={busy}
                      onClick={() => decideTransfer(report.pending_transfer.id, 'accept')}
                    >
                      Accept transfer
                    </button>
                  ) : null}
                  {report.pending_transfer.can_decline ? (
                    <button
                      className="btn ghost small"
                      type="button"
                      disabled={busy}
                      onClick={() => decideTransfer(report.pending_transfer.id, 'decline')}
                    >
                      Decline
                    </button>
                  ) : null}
                  {report.pending_transfer.can_cancel ? (
                    <button
                      className="btn ghost small"
                      type="button"
                      disabled={busy}
                      onClick={() => cancelTransfer(report.pending_transfer.id)}
                    >
                      Cancel request
                    </button>
                  ) : null}
                </div>
              </div>
            ) : null}

            {report.can_claim ? (
              <>
                <p className="muted tiny" style={{ marginBottom: 8 }}>
                  This report is unassigned. Claiming is first come, first served; if somebody
                  else gets there first you will be told so.
                </p>
                <button className="btn" type="button" onClick={claimReport} disabled={busy}>
                  Claim this report
                </button>
              </>
            ) : null}

            {report.permissions?.can_release ? (
              <div style={{ marginTop: 12 }}>
                {releaseOpen ? (
                  <>
                    <div className="field">
                      <label htmlFor="release-reason">Why are you releasing this report?</label>
                      <input
                        id="release-reason"
                        className="input"
                        value={releaseReason}
                        onChange={(event) => setReleaseReason(event.target.value)}
                        placeholder="Required. The reason is kept in the history."
                      />
                    </div>
                    <div className="row" style={{ gap: 8, marginTop: 8 }}>
                      <button className="btn small" type="button" onClick={releaseReport} disabled={busy}>
                        Release to the pool
                      </button>
                      <button
                        className="btn ghost small"
                        type="button"
                        onClick={() => {
                          setReleaseOpen(false);
                          setReleaseReason('');
                        }}
                        disabled={busy}
                      >
                        Keep it
                      </button>
                    </div>
                  </>
                ) : (
                  <button
                    className="btn ghost small"
                    type="button"
                    onClick={() => setReleaseOpen(true)}
                    disabled={busy || report.pending_transfer}
                  >
                    Release report
                  </button>
                )}
              </div>
            ) : null}

            {report.permissions?.can_request_transfer && !report.pending_transfer ? (
              <div style={{ marginTop: 14, borderTop: '1px solid var(--lav-300)', paddingTop: 12 }}>
                <h3 style={{ fontSize: 14, marginBottom: 6 }}>Transfer to another handler</h3>
                <p className="muted tiny" style={{ marginBottom: 8 }}>
                  They must accept before ownership changes. Only eligible people are listed:
                  excluded, inactive and non-claiming accounts never appear.
                </p>
                <div className="field">
                  <label htmlFor="transfer-to">Proposed recipient</label>
                  <select
                    id="transfer-to"
                    className="select"
                    value={transferTo}
                    onChange={(event) => setTransferTo(event.target.value)}
                  >
                    <option value="">Choose a person</option>
                    {recipients.map((person) => (
                      <option key={person.id} value={person.id}>
                        {person.full_name} · {person.role_label}
                        {person.open_cases !== null ? ` · ${person.open_cases} open` : ''}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="field" style={{ marginTop: 8 }}>
                  <label htmlFor="transfer-reason">Reason for the transfer</label>
                  <input
                    id="transfer-reason"
                    className="input"
                    value={transferReason}
                    onChange={(event) => setTransferReason(event.target.value)}
                    placeholder="e.g. Needs a specialist from the Guidance Office"
                  />
                </div>
                <button
                  className="btn small"
                  type="button"
                  onClick={requestTransfer}
                  disabled={busy || !transferTo || !transferReason.trim()}
                  style={{ marginTop: 8 }}
                >
                  Send transfer request
                </button>
              </div>
            ) : null}

            {report.permissions?.can_request_update && report.assigned_to ? (
              <button
                className="btn ghost small"
                type="button"
                disabled={busy}
                style={{ marginTop: 12 }}
                onClick={async () => {
                  setBusy(true);
                  const result = await api(`/api/reports/staff/${id}/request-update/`, {
                    method: 'POST',
                    body: { note: 'Please post a progress update.' },
                  });
                  setBusy(false);
                  if (result.ok) setNotice(result.data.detail);
                  else setError(errorMessage(result.data, 'Could not request an update.'));
                }}
              >
                Request a progress update
              </button>
            ) : null}
          </section>

          <section className="card case-card">
            <h2>Case management</h2>

            {canTriage ? (
              <>
                <div className="case-section">
                  <div className="case-section-head">
                    <h3>Assignment</h3>
                    <span className="muted tiny">
                      Choose who handles this case. Moving an assigned report keeps a reason.
                    </span>
                  </div>
                  <div className="field">
                    <label htmlFor="assignee">Assigned case handler</label>
                    <select
                      id="assignee"
                      className="select"
                      value={assignee}
                      onChange={(event) => setAssignee(event.target.value)}
                    >
                      <option value="">Unassigned queue</option>
                      {personnel.map((person) => (
                        <option key={person.id} value={person.id}>
                          {person.name} · {person.role_label}
                        </option>
                      ))}
                    </select>
                  </div>
                  {report.assigned_to ? (
                    <div className="field" style={{ marginTop: 10 }}>
                      <label htmlFor="reassign-reason">Reason for reassignment</label>
                      <input
                        id="reassign-reason"
                        className="input"
                        value={reassignReason}
                        onChange={(event) => setReassignReason(event.target.value)}
                        placeholder="Required when reassigning"
                      />
                    </div>
                  ) : null}
                  <button
                    className="btn"
                    type="button"
                    onClick={() => applyAssignee()}
                    disabled={busy}
                    style={{ marginTop: 10 }}
                  >
                    Save assignment
                  </button>
                </div>

                {assignableRecommendations.length ? (
                  <div className="case-section">
                    <div className="case-section-head">
                      <h3>Recommended assignees</h3>
                      <span className="muted tiny">
                        Suggestions only. Review department, availability and workload before
                        choosing.
                      </span>
                    </div>
                    <div className="stack">
                      {assignableRecommendations.map((person) => {
                        const reasons = person.reasons.filter(
                          (reason) => !/^\d+ open cases?$/i.test(reason),
                        );
                        return (
                          <button
                            key={person.id}
                            type="button"
                            className="queue-row recommendation"
                            onClick={() => applyAssignee(person.id)}
                            disabled={busy}
                          >
                            <span className="queue-copy">
                              <strong>{person.full_name}</strong>
                              <span className="muted tiny">
                                {person.username}
                                {reasons.length ? ` · ${reasons.join(' · ')}` : ''}
                              </span>
                            </span>
                            <span className="queue-badge">{person.open_cases} open</span>
                          </button>
                        );
                      })}
                    </div>
                  </div>
                ) : null}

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
                    style={{ marginTop: 10 }}
                  >
                    Update priority
                  </button>
                </div>

                {canManage ? (
                  <div className="case-section">
                    <div className="case-section-head">
                      <h3>Status</h3>
                      <span className="muted tiny">Keep the reporter’s view up to date.</span>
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
                        placeholder="e.g. Forwarded to the Guidance Office"
                      />
                    </div>
                    <button
                      className="btn"
                      type="button"
                      onClick={applyStatus}
                      disabled={busy || status === report.status}
                      style={{ marginTop: 10 }}
                    >
                      Update status
                    </button>
                  </div>
                ) : (
                  <div className="case-section">
                    <div className="info-note">
                      <Icon name="lock" size={16} />
                      <span>
                        {report.assigned_to_name
                          ? `Assigned to ${report.assigned_to_name}. Only the current handler or an administrator can change it or reply.`
                          : 'Unassigned. Anyone whose role may claim reports can take it from the pool; until then it can only be read.'}
                      </span>
                    </div>
                  </div>
                )}

                <div className="case-section">
                  <div className="case-section-head">
                    <h3>Conflict of interest</h3>
                    <span className="muted tiny">
                      Select anyone with a personal connection to this case. Selected staff
                      cannot open this report.
                    </span>
                  </div>
                  <div className="check-list">
                    {conflictPeople.map((person) => (
                      <label key={person.id} className="check-row">
                        <input
                          type="checkbox"
                          checked={involved.includes(person.id)}
                          onChange={(event) =>
                            setInvolved((current) =>
                              event.target.checked
                                ? [...current, person.id]
                                : current.filter((value) => value !== person.id),
                            )
                          }
                        />
                        <span>
                          {person.name}
                          <span className="muted"> · {person.role_label}</span>
                        </span>
                      </label>
                    ))}
                  </div>
                  <button
                    className="btn"
                    type="button"
                    onClick={saveInvolved}
                    disabled={busy}
                    style={{ marginTop: 10 }}
                  >
                    Save people involved
                  </button>
                </div>
              </>
            ) : (
              <div className="info-note">
                <Icon name="lock" size={16} />
                <span>
                  {report.assigned_to_name
                    ? `Assigned to ${report.assigned_to_name}. Only the current handler or an administrator can change it or reply.`
                    : 'Unassigned. Anyone whose role may claim reports can take it from the pool; until then it can only be read.'}
                </span>
              </div>
            )}
          </section>

        </div>
      </div>

      {identity ? (
        <Modal
          title={`Reporter identity · ${report.reference}`}
          onClose={() => setIdentity(null)}
        >
          <div className="card" style={{ background: 'var(--lav-100)', border: 0 }}>
            <strong style={{ fontSize: 16 }}>{identity.identity.full_name}</strong>
            <div className="muted tiny" style={{ marginTop: 4 }}>
              Student ID {identity.identity.student_id || '—'} · Account ID{' '}
              {identity.identity.account_id}
            </div>
            <div className="muted tiny">
              {identity.identity.program || 'Program not recorded'} ·{' '}
              {identity.identity.year_level || 'Year not recorded'}
            </div>
          </div>
          <p className="muted tiny" style={{ marginTop: 10 }}>
            {identity.warning}
          </p>
          <p className="muted tiny">
            Access expires {formatDateTime(identity.identity.access_expires_at)}. This reveal is
            recorded against your account.
          </p>
          <div className="row" style={{ justifyContent: 'flex-end' }}>
            <button className="btn" type="button" onClick={() => setIdentity(null)}>
              Close
            </button>
          </div>
        </Modal>
      ) : null}
    </>
  );
}
