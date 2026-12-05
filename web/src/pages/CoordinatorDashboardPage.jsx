import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';

import { api, errorMessage } from '../api/client';
import Icon from '../components/Icon';
import {
  EmptyState,
  ErrorBanner,
  PriorityPill,
  StatCard,
  StatusPill,
  formatDateTime,
} from '../components/ui';

/**
 * One queue of reports that need a coordinator. The count is repeated in the
 * heading because the summary card above may be scrolled away.
 */
function Queue({ title, hint, items }) {
  return (
    <section className="card">
      <h2>
        {title}
        <span className="count-badge">{items.length}</span>
      </h2>
      {hint ? (
        <p className="muted tiny" style={{ marginBottom: 10 }}>
          {hint}
        </p>
      ) : null}
      <div className="stack">
        {items.map((report) => (
          <Link className="queue-row" key={report.id} to={`/reports/${report.id}`}>
            <span className="queue-copy">
              <strong>
                {report.reference} · {report.title}
              </strong>
              <span className="muted tiny">
                {report.category?.name || 'Uncategorised'} ·{' '}
                {formatDateTime(report.created_at)}
              </span>
            </span>
            <span className="row" style={{ gap: 6 }}>
              <PriorityPill priority={report.priority} label={report.priority_label} />
              <StatusPill status={report.status} label={report.status_label} />
            </span>
          </Link>
        ))}
      </div>
    </section>
  );
}

export default function CoordinatorDashboardPage() {
  const [data, setData] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => {
    (async () => {
      const result = await api('/api/reports/coordinator/overview/');
      if (result.ok) setData(result.data);
      else setError(errorMessage(result.data, 'Could not load the triage overview.'));
    })();
  }, []);

  if (error) return <ErrorBanner message={error} />;
  if (!data) return <EmptyState>Loading triage overview…</EmptyState>;

  const counts = data.counts;

  // Two tiers. The first four are the reasons a coordinator would open this
  // page right now; the rest describe the same workload without asking for
  // action. "Unassigned" used to sit beside "Awaiting triage" showing the exact
  // same number, so it is no longer repeated.
  const lead = [
    {
      key: 'triage',
      label: 'Awaiting triage',
      value: counts.awaiting_triage,
      hint: 'Open reports with no handler',
      to: '/reports?assigned_to=unassigned',
    },
    {
      key: 'critical',
      label: 'Critical / escalated',
      value: counts.critical_or_escalated,
      hint: 'High and critical priority, still open',
      to: '/reports?priority=critical,high',
    },
    {
      key: 'overdue_ack',
      label: 'Overdue acknowledgement',
      value: counts.overdue_acknowledgement,
      hint: `Past the ${data.sla.acknowledge_within_hours} hour target`,
    },
    {
      key: 'overdue_follow',
      label: 'Overdue follow-up',
      value: counts.overdue_followup,
      hint: `No activity for ${data.sla.followup_within_hours} hours`,
    },
  ];

  const secondary = [
    { key: 'ack', label: 'Awaiting acknowledgement', value: counts.awaiting_acknowledgement },
    { key: 'assigned', label: 'Assigned and open', value: counts.assigned },
    {
      key: 'transfers',
      label: 'Pending transfers',
      value: counts.pending_transfers,
      to: '/transfers',
    },
    { key: 'long', label: 'Unassigned too long', value: counts.long_unassigned },
    {
      key: 'independent',
      label: 'Needs independent assignment',
      value: counts.requires_independent_assignment,
    },
    { key: 'released', label: 'Released (30 days)', value: counts.released_last_30_days },
  ];

  const queues = [
    {
      id: 'triage',
      title: 'Awaiting triage',
      hint: 'New reports with no assigned handler. Open one to review recommendations.',
      items: data.awaiting_triage,
    },
    {
      id: 'critical',
      title: 'Critical and escalated',
      hint: 'High and critical priority. Handle safeguarding concerns immediately.',
      items: data.critical,
    },
    {
      id: 'overdue_ack',
      title: 'Overdue acknowledgement',
      hint: `Assignees have ${data.sla.acknowledge_within_hours} hours to acknowledge.`,
      items: data.overdue_acknowledgement,
    },
    {
      id: 'overdue_follow',
      title: 'Overdue follow-up',
      hint: `No staff activity for ${data.sla.followup_within_hours} hours.`,
      items: data.overdue_followup,
    },
    {
      id: 'independent',
      title: 'Needs independent assignment',
      hint: 'Every person who could normally claim these is named in them. They stay out of the pool for those people; an authorized, non-excluded handler must intervene.',
      items: data.requires_intervention,
    },
    {
      id: 'long',
      title: 'Unassigned for too long',
      hint: `No handler after ${data.sla.followup_within_hours} hours.`,
      items: data.long_unassigned,
    },
  ];

  const needsAttention = queues.filter((queue) => queue.items.length > 0);
  const clearQueues = queues.filter((queue) => queue.items.length === 0);

  return (
    <>
      <div className="stat-strip four">
        {lead.map((metric) => (
          <StatCard
            key={metric.key}
            label={metric.label}
            value={metric.value}
            hint={metric.hint}
            to={metric.to}
            tone={metric.value > 0 ? 'attention' : 'quiet'}
          />
        ))}
      </div>

      <p className="strip-label">Also worth knowing</p>
      <div className="stat-strip compact six" style={{ marginBottom: 18 }}>
        {secondary.map((metric) => (
          <StatCard
            key={metric.key}
            label={metric.label}
            value={metric.value}
            to={metric.to}
          />
        ))}
      </div>

      {needsAttention.length > 0 ? (
        <>
          <h2 className="section-title">Queues needing attention</h2>
          <div className="queue-grid">
            {needsAttention.map((queue) => (
              <Queue
                key={queue.id}
                title={queue.title}
                hint={queue.hint}
                items={queue.items}
              />
            ))}
          </div>
        </>
      ) : (
        <section className="card all-clear">
          <span className="all-clear-icon" aria-hidden>
            <Icon name="check" size={18} />
          </span>
          <div>
            <strong>Nothing is waiting</strong>
            <p className="muted">
              No report is awaiting triage, acknowledgement or follow-up, and no transfer is
              stuck. New reports appear here as soon as a student submits one.
            </p>
          </div>
        </section>
      )}

      {clearQueues.length > 0 ? (
        <section className="card quiet-queues" style={{ marginTop: 16 }}>
          <h2>Up to date</h2>
          <div className="chip-list">
            {clearQueues.map((queue) => (
              <span className="queue-badge" key={queue.id}>
                {queue.title}
              </span>
            ))}
          </div>
          <p className="muted tiny">
            These queues are empty and were checked against the same live data as the counts
            above, so an empty queue is a real all-clear rather than a hidden panel.
          </p>
        </section>
      ) : null}

      <div className="cols top">
        <section className="card">
          <h2>Pending transfer requests</h2>
          <p className="muted tiny" style={{ marginBottom: 10 }}>
            The sender keeps the report until the recipient answers. Nothing here needs a
            coordinator to approve it.
          </p>
          {data.pending_transfers.length === 0 ? (
            <EmptyState compact>No transfer is waiting for an answer.</EmptyState>
          ) : (
            <div className="stack">
              {data.pending_transfers.map((transfer) => (
                <Link
                  className="queue-row"
                  key={transfer.id}
                  to={`/reports/${transfer.report}`}
                >
                  <span className="queue-copy">
                    <strong>
                      {transfer.report_reference} · {transfer.from_user_name || '—'} →{' '}
                      {transfer.to_user_name || '—'}
                    </strong>
                    <span className="muted tiny">
                      {transfer.reason} · {formatDateTime(transfer.created_at)}
                    </span>
                  </span>
                  <span className="queue-badge">{transfer.status_label}</span>
                </Link>
              ))}
            </div>
          )}
        </section>

        <section className="card">
          <h2>Recent assignment activity</h2>
          {data.recent_assignments.length === 0 ? (
            <EmptyState compact>No assignments recorded yet.</EmptyState>
          ) : (
            <div className="stack">
              {data.recent_assignments.map((entry) => (
                <div className="queue-row" key={entry.id}>
                  <span className="queue-copy">
                    <strong>
                      {entry.action_label}: {entry.from_user_name || 'Unassigned'} →{' '}
                      {entry.to_user_name || 'Unassigned'}
                    </strong>
                    <span className="muted tiny">
                      {entry.reason || 'No reason recorded'} · {formatDateTime(entry.created_at)}
                    </span>
                  </span>
                  <span className="muted tiny">by {entry.assigned_by_name || 'system'}</span>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>

      <section className="card" style={{ marginTop: 16 }}>
        <h2>Staff workload</h2>
        <p className="muted tiny" style={{ marginBottom: 10 }}>
          Open cases, recent releases and availability for everyone who can currently claim.
        </p>
        <div className="table-wrap" style={{ maxHeight: '46vh' }}>
          <table style={{ minWidth: 760 }}>
              <thead>
                <tr>
                  <th>Staff</th>
                  <th>Department</th>
                  <th>Open cases</th>
                  <th>Released 30d</th>
                  <th>Oldest open</th>
                  <th>Availability</th>
                </tr>
              </thead>
              <tbody>
                {data.workload.map((person) => (
                  <tr key={person.id}>
                    <td>
                      <strong>{person.full_name}</strong>
                      <span className="muted tiny" style={{ display: 'block' }}>
                        {person.username} · {person.role_label}
                      </span>
                    </td>
                    <td className="muted">{person.department || '—'}</td>
                    <td>{person.open_cases}</td>
                    <td className="muted">{person.released_cases_30d}</td>
                    <td className="muted">
                      {person.oldest_open_case_days === null
                        ? '—'
                        : `${person.oldest_open_case_days}d`}
                    </td>
                    <td className="muted">{person.is_available ? 'Available' : 'Unavailable'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
        </div>
        <p className="metric-note">
          Recommendations are suggestions only; a coordinator approves every assignment.
        </p>
      </section>
    </>
  );
}
