import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';

import { api, errorMessage } from '../api/client';
import { useAuth } from '../auth/AuthContext';
import {
  EmptyState,
  ErrorBanner,
  Modal,
  formatDateTime,
} from '../components/ui';

const TABS = [
  ['all', 'All requests'],
  ['pending', 'Awaiting my decision'],
  ['mine', 'My requests'],
];

const STATUS_TONE = {
  pending: { background: 'var(--status-review-bg)', color: 'var(--status-review-fg)' },
  approved: { background: 'var(--status-resolved-bg)', color: 'var(--status-resolved-fg)' },
  denied: { background: 'var(--danger-bg)', color: 'var(--danger)' },
  revoked: { background: 'var(--status-closed-bg)', color: 'var(--status-closed-fg)' },
  expired: { background: 'var(--status-closed-bg)', color: 'var(--status-closed-fg)' },
};

export default function DisclosurePage() {
  const { user } = useAuth();
  const [tab, setTab] = useState('all');
  const [requests, setRequests] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);
  const [decision, setDecision] = useState(null);
  const [note, setNote] = useState('');
  const [identity, setIdentity] = useState(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    const params = new URLSearchParams();
    if (tab === 'pending') params.set('pending', 'true');
    if (tab === 'mine') params.set('mine', 'true');
    const result = await api(`/api/disclosure/requests/?${params.toString()}`);
    if (result.ok) setRequests(result.data);
    else setError(errorMessage(result.data, 'Could not load disclosure requests.'));
    setLoading(false);
  }, [tab]);

  useEffect(() => {
    load();
  }, [load]);

  const decide = async (request, action) => {
    setBusy(true);
    setError('');
    const result = await api(`/api/disclosure/requests/${request.id}/${action}/`, {
      method: 'POST',
      body: { note },
    });
    setBusy(false);
    if (result.ok) {
      setDecision(null);
      setNote('');
      setNotice(
        action === 'approve'
          ? 'Disclosure approved. The requester can now reveal the identity until the window closes.'
          : 'Disclosure denied.',
      );
      load();
    } else {
      setError(errorMessage(result.data, `Could not ${action} the request.`));
    }
  };

  const revoke = async (request) => {
    const reason = window.prompt('Why is this disclosure being revoked?');
    if (!reason) return;
    setBusy(true);
    setError('');
    const result = await api(`/api/disclosure/requests/${request.id}/revoke/`, {
      method: 'POST',
      body: { reason },
    });
    setBusy(false);
    if (result.ok) {
      setNotice('Disclosure revoked. Access closes immediately.');
      load();
    } else {
      setError(errorMessage(result.data, 'Could not revoke the disclosure.'));
    }
  };

  const reveal = async (request) => {
    setBusy(true);
    setError('');
    const result = await api(`/api/disclosure/requests/${request.id}/identity/`, {
      method: 'POST',
    });
    setBusy(false);
    if (result.ok) {
      setIdentity({ request, ...result.data });
      load();
    } else {
      setError(errorMessage(result.data, 'Could not reveal the identity.'));
    }
  };

  return (
    <>
      <div className="tabs">
        {TABS.map(([value, label]) => (
          <button
            key={value}
            type="button"
            className={tab === value ? 'tab active' : 'tab'}
            onClick={() => setTab(value)}
          >
            {label}
          </button>
        ))}
      </div>

      <ErrorBanner message={error} />
      {notice ? <div className="success-banner">{notice}</div> : null}

      <p className="muted tiny" style={{ marginBottom: 12 }}>
        Signed in as {user?.username}. An identity may only be revealed after a second
        safeguarding approver decides a request, and every reveal is logged.
      </p>

      {loading ? (
        <EmptyState>Loading disclosure requests…</EmptyState>
      ) : requests.length === 0 ? (
        <EmptyState>
          {tab === 'pending'
            ? 'No disclosure request is waiting for your decision.'
            : 'No disclosure requests yet.'}
        </EmptyState>
      ) : (
        <div className="stack">
          {requests.map((request) => {
            const tone = STATUS_TONE[request.effective_status] || STATUS_TONE.pending;
            return (
              <section className="card" key={request.id}>
                <div className="row between" style={{ gap: 12, flexWrap: 'wrap' }}>
                  <div>
                    <strong>
                      <Link to={`/reports/${request.report}`}>{request.report_reference}</Link> ·{' '}
                      {request.report_title}
                    </strong>
                    <div className="muted tiny">
                      Requested by {request.requested_by_name} ({request.requested_by_account}) ·{' '}
                      {formatDateTime(request.created_at)}
                    </div>
                  </div>
                  <span className="pill" style={tone}>
                    {request.status_label}
                    {request.effective_status === 'expired' ? ' (expired)' : ''}
                  </span>
                </div>

                <p style={{ marginTop: 10, fontSize: 13, lineHeight: 1.6 }}>{request.reason}</p>

                {request.decided_by_name ? (
                  <p className="muted tiny">
                    Decided by {request.decided_by_name} · {formatDateTime(request.decided_at)}
                    {request.decision_note ? ` — ${request.decision_note}` : ''}
                  </p>
                ) : null}
                {request.effective_status === 'approved' ? (
                  <p className="muted tiny">
                    Access open until {formatDateTime(request.access_expires_at)} ·{' '}
                    {request.access_log_count} reveal{request.access_log_count === 1 ? '' : 's'}
                  </p>
                ) : null}
                {request.revoke_reason ? (
                  <p className="muted tiny">Revoked: {request.revoke_reason}</p>
                ) : null}

                <div className="row" style={{ gap: 8, marginTop: 10, flexWrap: 'wrap' }}>
                  {request.can_decide ? (
                    <>
                      <button
                        className="btn"
                        type="button"
                        disabled={busy}
                        onClick={() => {
                          setDecision({ request, action: 'approve' });
                          setNote('');
                        }}
                      >
                        Approve
                      </button>
                      <button
                        className="btn ghost"
                        type="button"
                        disabled={busy}
                        onClick={() => {
                          setDecision({ request, action: 'deny' });
                          setNote('');
                        }}
                      >
                        Deny
                      </button>
                    </>
                  ) : null}
                  {request.can_view_identity ? (
                    <button className="btn" type="button" disabled={busy} onClick={() => reveal(request)}>
                      Reveal identity
                    </button>
                  ) : null}
                  {request.can_revoke ? (
                    <button className="btn ghost" type="button" disabled={busy} onClick={() => revoke(request)}>
                      Revoke
                    </button>
                  ) : null}
                  <Link className="btn ghost" to={`/reports/${request.report}`}>
                    Open report
                  </Link>
                </div>
              </section>
            );
          })}
        </div>
      )}

      {decision ? (
        <Modal
          title={`${decision.action === 'approve' ? 'Approve' : 'Deny'} disclosure for ${decision.request.report_reference}`}
          onClose={() => setDecision(null)}
        >
          <p className="muted" style={{ fontSize: 13, lineHeight: 1.6 }}>
            {decision.action === 'approve'
              ? 'Approving opens the reporter identity to the requester and to you for a limited time. Every reveal is logged.'
              : 'Denying keeps the reporter anonymous. The requester is notified.'}
          </p>
          <div className="field" style={{ marginTop: 12 }}>
            <label htmlFor="decision-note">Decision note (optional)</label>
            <textarea
              id="decision-note"
              className="input"
              rows={3}
              value={note}
              onChange={(event) => setNote(event.target.value)}
              placeholder="Safeguarding context for the record"
            />
          </div>
          <div className="row" style={{ justifyContent: 'flex-end', gap: 8 }}>
            <button className="btn ghost" type="button" onClick={() => setDecision(null)}>
              Cancel
            </button>
            <button
              className="btn"
              type="button"
              disabled={busy}
              onClick={() => decide(decision.request, decision.action)}
            >
              {decision.action === 'approve' ? 'Approve disclosure' : 'Deny disclosure'}
            </button>
          </div>
        </Modal>
      ) : null}

      {identity ? (
        <Modal title={`Reporter identity · ${identity.request.report_reference}`} onClose={() => setIdentity(null)}>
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
