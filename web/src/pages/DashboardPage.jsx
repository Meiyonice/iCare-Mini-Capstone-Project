import { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';

import { api, errorMessage } from '../api/client';
import DataTable from '../components/DataTable';
import {
  EmptyState,
  ErrorBanner,
  StatCard,
  StatusPill,
  TypePill,
  formatDate,
} from '../components/ui';

// Status keys that mean "still being worked on". The API accepts a comma
// separated list, so one card can open the exact same set of reports it counts.
const OPEN_STATUSES = 'submitted,under_review,in_progress,awaiting_info';

export default function DashboardPage() {
  const navigate = useNavigate();
  const [stats, setStats] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => {
    (async () => {
      const result = await api('/api/reports/stats/');
      if (result.ok) setStats(result.data);
      else setError(errorMessage(result.data, 'Could not load statistics.'));
    })();
  }, []);

  if (error) return <ErrorBanner message={error} />;
  if (!stats) return <EmptyState>Loading overview…</EmptyState>;

  const maxStatus = Math.max(...stats.by_status.map((item) => item.count), 1);
  const maxCategory = Math.max(...stats.by_category.map((item) => item.count), 1);
  const maxPriority = Math.max(...(stats.by_priority || []).map((item) => item.count), 1);

  return (
    <>
      <div className="stat-strip six">
        <StatCard
          label="Total in scope"
          value={stats.total}
          hint="Reports you may see"
          to="/reports"
        />
        <StatCard
          label="Unassigned"
          value={stats.unassigned}
          hint="Waiting for a handler"
          to="/reports?assigned_to=unassigned"
          // The brand fill appears only when there is work to pick up, so it
          // always means "act here" rather than decorating a zero.
          tone={stats.unassigned > 0 ? 'attention' : 'quiet'}
        />
        <StatCard
          label="Assigned to me"
          value={stats.assigned_to_me}
          hint="Your caseload"
          to="/reports?assigned_to=me"
        />
        <StatCard
          label="Open"
          value={stats.open}
          hint="Not resolved or closed"
          to={`/reports?status=${OPEN_STATUSES}`}
        />
        <StatCard label="Awaiting reply" value={stats.awaiting_reply} hint="Student replied last" />
        <StatCard
          label="Resolved"
          value={stats.resolved}
          hint="Resolved, not yet closed"
          to="/reports?status=resolved"
        />
      </div>

      <div className="cols">
        <section className="card">
          <h2>Reports by status</h2>
          {stats.by_status.map((item) => (
            <Link className="bar-row link" key={item.status} to={`/reports?status=${item.status}`}>
              <span className="muted">{item.label}</span>
              <div className="bar">
                <span style={{ width: `${(item.count / maxStatus) * 100}%` }} />
              </div>
              <strong style={{ textAlign: 'right' }}>{item.count}</strong>
            </Link>
          ))}

          <h2 style={{ marginTop: 20 }}>Reports by type</h2>
          <div className="row between">
            <span className="muted">Anonymous</span>
            <strong>{stats.by_type.anonymous}</strong>
          </div>
          <div className="row between" style={{ marginTop: 8 }}>
            <span className="muted">Confidential</span>
            <strong>{stats.by_type.confidential}</strong>
          </div>
        </section>

        <section className="card">
          <h2>Reports by category</h2>
          {stats.by_category.length === 0 ? (
            <EmptyState>No reports yet.</EmptyState>
          ) : (
            stats.by_category.map((item) => (
              <Link
                className="bar-row link"
                key={item.name}
                to={`/reports?category=${encodeURIComponent(item.slug || item.name)}`}
              >
                <span className="muted" title={item.name}>
                  {item.name.length > 18 ? `${item.name.slice(0, 18)}…` : item.name}
                </span>
                <div className="bar">
                  <span style={{ width: `${(item.count / maxCategory) * 100}%` }} />
                </div>
                <strong style={{ textAlign: 'right' }}>{item.count}</strong>
              </Link>
            ))
          )}

          {stats.by_priority?.length ? (
            <>
              <h2 style={{ marginTop: 20 }}>Reports by priority</h2>
              {stats.by_priority.map((item) => (
                <Link
                  className="bar-row link"
                  key={item.priority}
                  to={`/reports?priority=${item.priority}`}
                >
                  <span className="muted">{item.label}</span>
                  <div className="bar">
                    <span style={{ width: `${(item.count / maxPriority) * 100}%` }} />
                  </div>
                  <strong style={{ textAlign: 'right' }}>{item.count}</strong>
                </Link>
              ))}
            </>
          ) : null}
        </section>
      </div>

      <section className="card" style={{ marginTop: 16 }}>
        <div className="row between" style={{ marginBottom: 12 }}>
          <h2 style={{ margin: 0 }}>Recent activity</h2>
          <button className="btn ghost small" type="button" onClick={() => navigate('/reports')}>
            View all reports
          </button>
        </div>

        {stats.recent.length === 0 ? (
          <EmptyState>No reports have been submitted yet.</EmptyState>
        ) : (
          <DataTable
            minWidth={820}
            maxHeight="46vh"
            columns={[
              { key: 'reference', label: 'Reference' },
              { key: 'title', label: 'Title' },
              { key: 'category', label: 'Category' },
              { key: 'type', label: 'Type' },
              { key: 'reporter', label: 'Reporter' },
              { key: 'status', label: 'Status' },
              { key: 'received', label: 'Received' },
            ]}
            rows={stats.recent}
            groupByDate
            dateKey="created_at"
            renderRow={(report) => (
              <tr
                key={report.id}
                className="row-link"
                onClick={() => navigate(`/reports/${report.id}`)}
              >
                {/* A real link gives keyboard and screen-reader users the same
                    destination as the row click. */}
                <td className="mono">
                  <Link
                    className="row-ref"
                    to={`/reports/${report.id}`}
                    onClick={(event) => event.stopPropagation()}
                  >
                    {report.reference}
                  </Link>
                </td>
                <td>{report.title}</td>
                <td className="muted">{report.category?.name}</td>
                <td>
                  <TypePill type={report.report_type} />
                </td>
                <td className="muted">{report.reporter?.label}</td>
                <td>
                  <StatusPill status={report.status} label={report.status_label} />
                </td>
                <td className="muted">{formatDate(report.created_at)}</td>
              </tr>
            )}
          />
        )}
      </section>
    </>
  );
}
