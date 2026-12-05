import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';

import { api, errorMessage } from '../api/client';
import Icon from '../components/Icon';
import {
  EmptyState,
  ErrorBanner,
  PriorityPill,
  StatCard,
  StatusPill,
  TypePill,
  formatDateTime,
} from '../components/ui';

/**
 * The shared pool of unassigned reports.
 *
 * Claiming is first come, first served: the button posts to the claim endpoint
 * and the backend decides who won. A 409 here means somebody else got there
 * first, so the row is removed and the pool reloaded rather than silently
 * pretending the claim worked.
 */
export default function AssignmentPoolPage() {
  const navigate = useNavigate();
  const [tab, setTab] = useState('pool');
  const [rows, setRows] = useState([]);
  const [recommended, setRecommended] = useState([]);
  const [capabilities, setCapabilities] = useState(null);
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [search, setSearch] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    const params = new URLSearchParams({ recommended: '1' });
    if (search.trim()) params.set('search', search.trim());
    const [pool, recommendedResult, caps] = await Promise.all([
      api(`/api/reports/staff/pool/?${params.toString()}`),
      api('/api/reports/staff/recommended/'),
      api('/api/reports/staff/capabilities/'),
    ]);

    if (pool.ok) {
      setRows(pool.data.results || []);
      setError('');
    } else {
      setError(errorMessage(pool.data, 'Could not load the unassigned pool.'));
    }
    if (recommendedResult.ok) setRecommended(recommendedResult.data.recommendations || []);
    if (caps.ok) setCapabilities(caps.data);
    setLoading(false);
  }, [search]);

  useEffect(() => {
    const timer = setTimeout(load, 250);
    return () => clearTimeout(timer);
  }, [load]);

  const claim = async (reportId) => {
    setBusyId(reportId);
    setError('');
    setNotice('');
    const result = await api(`/api/reports/staff/${reportId}/claim/`, { method: 'POST' });
    setBusyId(null);

    if (result.ok) {
      setNotice(`You are now handling report ${result.data.report.reference}.`);
      await load();
      navigate(`/reports/${reportId}`);
      return;
    }
    if (result.status === 409) {
      setError(result.data?.detail || 'Another person has already claimed this report.');
      await load();
      return;
    }
    setError(errorMessage(result.data, 'Could not claim the report.'));
  };

  const canClaim = capabilities?.can_claim ?? true;
  const poolScore = useMemo(() => {
    const map = new Map();
    rows.forEach((row) => {
      if (row.recommendation) map.set(row.id, row.recommendation);
    });
    return map;
  }, [rows]);

  return (
    <>
      <div className="stat-strip three">
        <StatCard
          label="Available now"
          value={capabilities?.pool_count ?? rows.length}
          hint="Unassigned reports you can claim"
          tone="attention"
        />
        <StatCard
          label="My open cases"
          value={capabilities?.my_open_count ?? '—'}
          hint="Open reports assigned to you"
          to="/reports?assigned_to=me"
        />
        <StatCard
          label="Awaiting my answer"
          value={capabilities?.transfers_awaiting_me ?? 0}
          hint="Transfers sent to you"
          to="/transfers"
        />
      </div>

      <div className="filter-bar">
        <div className="tabs">
          <button
            type="button"
            className={`tab${tab === 'pool' ? ' active' : ''}`}
            onClick={() => setTab('pool')}
          >
            Unassigned pool
          </button>
          <button
            type="button"
            className={`tab${tab === 'recommended' ? ' active' : ''}`}
            onClick={() => setTab('recommended')}
          >
            Recommended for me
          </button>
        </div>
        <div className="search-box">
          <Icon name="search" size={16} />
          <input
            className="input"
            placeholder="Search the pool…"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />
        </div>
        <button type="button" className="btn ghost small" onClick={load} disabled={loading}>
          Refresh
        </button>
      </div>

      <ErrorBanner message={error} />
      {notice ? <div className="success-banner">{notice}</div> : null}

      {!canClaim ? (
        <div className="info-note" style={{ marginBottom: 14 }}>
          <Icon name="lock" size={16} />
          <span>
            Your role can see the pool but cannot claim reports. An administrator can
            enable claiming for your role under Role permissions.
          </span>
        </div>
      ) : null}

      {tab === 'pool' ? (
        loading && rows.length === 0 ? (
          <EmptyState>Loading the unassigned pool…</EmptyState>
        ) : rows.length === 0 ? (
          <EmptyState>
            Nothing is waiting. New reports appear here as soon as a student submits one.
          </EmptyState>
        ) : (
          <section className="card">
            <h2>Unassigned reports</h2>
            <p className="muted tiny" style={{ marginBottom: 12 }}>
              First come, first served. The backend accepts exactly one claim per report;
              everyone else is told it was already taken.
            </p>
            <div className="stack">
              {rows.map((report) => {
                const suggestion = poolScore.get(report.id);
                return (
                  <div className="queue-row" key={report.id}>
                    <span className="queue-copy">
                      <Link to={`/reports/${report.id}`} className="row-ref">
                        <strong>
                          {report.reference} · {report.title}
                        </strong>
                      </Link>
                      <span className="muted tiny">
                        {report.category?.name || 'Uncategorised'} ·{' '}
                        {formatDateTime(report.created_at)}
                        {suggestion ? ` · fit ${suggestion.score}` : ''}
                      </span>
                      {suggestion?.reasons?.length ? (
                        <span className="muted tiny">
                          {suggestion.reasons.slice(0, 3).join(' · ')}
                        </span>
                      ) : null}
                    </span>
                    <span className="row" style={{ gap: 6, alignItems: 'center' }}>
                      <TypePill type={report.report_type} />
                      <PriorityPill priority={report.priority} label={report.priority_label} />
                      <StatusPill status={report.status} label={report.status_label} />
                      <button
                        className="btn small"
                        type="button"
                        disabled={!canClaim || busyId === report.id}
                        onClick={() => claim(report.id)}
                      >
                        {busyId === report.id ? 'Claiming…' : 'Claim'}
                      </button>
                    </span>
                  </div>
                );
              })}
            </div>
          </section>
        )
      ) : recommended.length === 0 ? (
        <EmptyState>
          No recommendations right now. Recommendations never claim a report for you; they
          only suggest where your expertise and current workload fit best.
        </EmptyState>
      ) : (
        <section className="card">
          <h2>Best fit for you</h2>
          <p className="muted tiny" style={{ marginBottom: 12 }}>
            Scored on expertise in the category, your current workload, department match and
            availability. Excluded personnel, inactive accounts and roles without claiming
            rights are filtered out before scoring.
          </p>
          <div className="stack">
            {recommended.map((item) => (
              <div className="queue-row recommendation" key={item.report}>
                <span className="queue-copy">
                  <Link to={`/reports/${item.report}`} className="row-ref">
                    <strong>
                      {item.reference} · {item.title}
                    </strong>
                  </Link>
                  <span className="muted tiny">
                    {item.category} · waiting {item.waiting_hours}h · fit {item.score}
                  </span>
                  <span className="muted tiny">{item.reasons.join(' · ')}</span>
                </span>
                <button
                  className="btn small"
                  type="button"
                  disabled={!canClaim || busyId === item.report}
                  onClick={() => claim(item.report)}
                >
                  {busyId === item.report ? 'Claiming…' : 'Claim'}
                </button>
              </div>
            ))}
          </div>
        </section>
      )}
    </>
  );
}
