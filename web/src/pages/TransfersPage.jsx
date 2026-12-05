import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';

import { api, errorMessage } from '../api/client';
import { useAuth } from '../auth/AuthContext';
import Icon from '../components/Icon';
import { EmptyState, ErrorBanner, formatDateTime } from '../components/ui';

const TABS = [
  ['incoming', 'Incoming'],
  ['outgoing', 'Outgoing'],
  ['all', 'All pending'],
];

/**
 * Transfer requests.
 *
 * A transfer only moves a report when the recipient accepts it. Until then the
 * sender keeps the report, which is shown explicitly on every row so nobody
 * thinks ownership has already changed.
 */
export default function TransfersPage() {
  const { isAdmin, isCoordinator } = useAuth();
  const canSeeAll = isAdmin || isCoordinator;
  const [tab, setTab] = useState('incoming');
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    const result = await api(`/api/reports/staff/transfers/?direction=${tab}`);
    if (result.ok) {
      setRows(result.data.results || []);
      setError('');
    } else {
      setError(errorMessage(result.data, 'Could not load transfer requests.'));
    }
    setLoading(false);
  }, [tab]);

  useEffect(() => {
    load();
  }, [load]);

  const decide = async (transferId, action) => {
    setBusyId(transferId);
    setError('');
    setNotice('');
    const result = await api(`/api/reports/staff/transfers/${transferId}/${action}/`, {
      method: 'POST',
      body: {},
    });
    setBusyId(null);
    if (result.ok) {
      setNotice(result.data.detail);
      await load();
    } else {
      setError(errorMessage(result.data, `Could not ${action} the transfer.`));
      await load();
    }
  };

  return (
    <>
      <div className="filter-bar">
        <div className="tabs">
          {TABS.filter(([value]) => value !== 'all' || canSeeAll).map(([value, label]) => (
            <button
              key={value}
              type="button"
              className={`tab${tab === value ? ' active' : ''}`}
              onClick={() => setTab(value)}
            >
              {label}
            </button>
          ))}
        </div>
        <button type="button" className="btn ghost small" onClick={load} disabled={loading}>
          Refresh
        </button>
      </div>

      <ErrorBanner message={error} />
      {notice ? <div className="success-banner">{notice}</div> : null}

      <div className="info-note" style={{ marginBottom: 14 }}>
        <Icon name="lock" size={16} />
        <span>
          The sender stays assigned until the recipient accepts. Accepting re-checks
          eligibility: a report naming the recipient, or a role that may no longer handle
          reports, blocks the transfer.
        </span>
      </div>

      {loading && rows.length === 0 ? (
        <EmptyState>Loading transfer requests…</EmptyState>
      ) : rows.length === 0 ? (
        <EmptyState>No transfer requests here.</EmptyState>
      ) : (
        <section className="card">
          <h2>{TABS.find(([value]) => value === tab)?.[1]} transfers</h2>
          <div className="stack">
            {rows.map((transfer) => (
              <div className="queue-row" key={transfer.id}>
                <span className="queue-copy">
                  <Link to={`/reports/${transfer.report}`} className="row-ref">
                    <strong>
                      {transfer.report_reference} · {transfer.report_title}
                    </strong>
                  </Link>
                  <span className="muted tiny">
                    {transfer.from_user_name || 'Unknown'} → {transfer.to_user_name || 'Unknown'}{' '}
                    · {transfer.status_label} · {formatDateTime(transfer.created_at)}
                  </span>
                  <span className="muted tiny">{transfer.reason}</span>
                </span>
                <span className="row" style={{ gap: 6 }}>
                  {transfer.can_accept ? (
                    <button
                      className="btn small"
                      type="button"
                      disabled={busyId === transfer.id}
                      onClick={() => decide(transfer.id, 'accept')}
                    >
                      Accept
                    </button>
                  ) : null}
                  {transfer.can_decline ? (
                    <button
                      className="btn ghost small"
                      type="button"
                      disabled={busyId === transfer.id}
                      onClick={() => decide(transfer.id, 'decline')}
                    >
                      Decline
                    </button>
                  ) : null}
                  {transfer.can_cancel ? (
                    <button
                      className="btn ghost small"
                      type="button"
                      disabled={busyId === transfer.id}
                      onClick={() => decide(transfer.id, 'cancel')}
                    >
                      Cancel
                    </button>
                  ) : null}
                </span>
              </div>
            ))}
          </div>
        </section>
      )}
    </>
  );
}
