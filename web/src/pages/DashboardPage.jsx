import { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';

import { api, errorMessage } from '../api/client';
import DataTable from '../components/DataTable';
import { EmptyState, ErrorBanner, StatusPill, TypePill, formatDate } from '../components/ui';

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

  return (
    <>
      <div className="grid-stats">
        <div className="stat accent">
          <span>Total in scope</span>
          <strong>{stats.total}</strong>
        </div>
        <div className="stat">
          <span>Unassigned</span>
          <strong>{stats.unassigned}</strong>
        </div>
        <div className="stat">
          <span>Assigned to me</span>
          <strong>{stats.assigned_to_me}</strong>
        </div>
        <div className="stat">
          <span>Awaiting reply</span>
          <strong>{stats.awaiting_reply}</strong>
        </div>
        <div className="stat">
          <span>Open</span>
          <strong>{stats.open}</strong>
        </div>
        <div className="stat">
          <span>Resolved</span>
          <strong>{stats.resolved}</strong>
        </div>
      </div>

      <div className="cols">
        <section className="card">
          <h2>Reports by status</h2>
          {stats.by_status.map((item) => (
            <div className="bar-row" key={item.status}>
              <span className="muted">{item.label}</span>
              <div className="bar">
                <span style={{ width: `${(item.count / maxStatus) * 100}%` }} />
              </div>
              <strong style={{ textAlign: 'right' }}>{item.count}</strong>
            </div>
          ))}

          <h2 style={{ marginTop: 24 }}>Reports by type</h2>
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
              <div className="bar-row" key={item.name}>
                <span className="muted" title={item.name}>
                  {item.name.length > 18 ? `${item.name.slice(0, 18)}…` : item.name}
                </span>
                <div className="bar">
                  <span style={{ width: `${(item.count / maxCategory) * 100}%` }} />
                </div>
                <strong style={{ textAlign: 'right' }}>{item.count}</strong>
              </div>
            ))
          )}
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
