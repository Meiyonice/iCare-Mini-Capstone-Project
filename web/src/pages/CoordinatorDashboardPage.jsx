import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';

import { api, errorMessage } from '../api/client';
import { useAuth } from '../auth/AuthContext';
import {
  EmptyState,
  ErrorBanner,
  PriorityPill,
  StatusPill,
  formatDateTime,
} from '../components/ui';

function Queue({ title, hint, items, empty }) {
  return (
    <section className="card">
      <h2>{title}</h2>
      {hint ? <p className="muted tiny" style={{ marginBottom: 10 }}>{hint}</p> : null}
      {items.length === 0 ? (
        <EmptyState>{empty}</EmptyState>
      ) : (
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
      )}
    </section>
  );
}

export default function CoordinatorDashboardPage() {
  const { user } = useAuth();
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

  return (
    <>
      <div className="grid-stats">
        <div className="stat accent">
          <span>Awaiting triage</span>
          <strong>{counts.awaiting_triage}</strong>
        </div>
        <div className="stat">
          <span>Awaiting acknowledgement</span>
          <strong>{counts.awaiting_acknowledgement}</strong>
        </div>
        <div className="stat">
          <span>Overdue acknowledgement</span>
          <strong>{counts.overdue_acknowledgement}</strong>
        </div>
        <div className="stat">
          <span>Overdue follow-up</span>
          <strong>{counts.overdue_followup}</strong>
        </div>
        <div className="stat">
          <span>Critical / escalated</span>
          <strong>{counts.critical_or_escalated}</strong>
        </div>
        <div className="stat">
          <span>Unassigned</span>
          <strong>{counts.unassigned}</strong>
        </div>
      </div>

      <div className="cols">
        <Queue
          title="Awaiting triage"
          hint="New reports with no assigned handler. Open one to review recommendations."
          items={data.awaiting_triage}
          empty="Every report has a handler."
        />
        <Queue
          title="Critical and escalated"
          hint="High and critical priority. Handle safeguarding concerns immediately."
          items={data.critical}
          empty="No high or critical reports right now."
        />
        <Queue
          title="Overdue acknowledgement"
          hint={`Assignees have ${data.sla.acknowledge_within_hours} hours to acknowledge.`}
          items={data.overdue_acknowledgement}
          empty="No assignment is past its acknowledgement target."
        />
        <Queue
          title="Overdue follow-up"
          hint={`No staff activity for ${data.sla.followup_within_hours} hours.`}
          items={data.overdue_followup}
          empty="No report is past its follow-up target."
        />
      </div>

      <div className="cols">
        <section className="card">
          <h2>Staff workload</h2>
          <div className="table-wrap" style={{ maxHeight: '40vh' }}>
            <table style={{ minWidth: 520 }}>
              <thead>
                <tr>
                  <th>Staff</th>
                  <th>Department</th>
                  <th>Open cases</th>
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
                    <td className="muted">{person.is_available ? 'Available' : 'Unavailable'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        <section className="card">
          <h2>Recent assignment activity</h2>
          {data.recent_assignments.length === 0 ? (
            <EmptyState>No assignments recorded yet.</EmptyState>
          ) : (
            <div className="stack">
              {data.recent_assignments.map((entry) => (
                <div className="queue-row" key={entry.id}>
                  <span className="queue-copy">
                    <strong>
                      {entry.from_user_name || 'Unassigned'} → {entry.to_user_name || 'Unassigned'}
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

      <p className="muted tiny" style={{ marginTop: 14 }}>
        Signed in as {user?.username}. Recommendations are suggestions only; a coordinator
        approves every assignment.
      </p>
    </>
  );
}
