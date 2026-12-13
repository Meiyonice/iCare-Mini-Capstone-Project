import { useEffect, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';

import { api, errorMessage } from '../api/client';
import DataTable from '../components/DataTable';
import ExportDialog from '../components/ExportDialog';
import Icon from '../components/Icon';
import TrendChart from '../components/TrendChart';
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

// Status bars keep the purple family for "new" and take a distinct colour only
// where the status itself means something (amber = being worked on, blue =
// waiting on the student, green = resolved, grey = closed).
const STATUS_BAR_COLORS = {
  submitted: 'var(--status-submitted-fg)',
  under_review: 'var(--status-review-fg)',
  in_progress: 'var(--status-progress-fg)',
  awaiting_info: 'var(--status-info-fg)',
  resolved: 'var(--status-resolved-fg)',
  closed: 'var(--status-closed-fg)',
};

// Priority is an urgency scale, so each level keeps a colour of its own.
const PRIORITY_BAR_COLORS = {
  critical: 'var(--danger)',
  high: 'var(--status-review-fg)',
  normal: 'var(--status-info-fg)',
  low: 'var(--status-closed-fg)',
};

const TYPE_BAR_COLORS = {
  anonymous: 'var(--brand-700)',
  confidential: 'var(--success)',
};

// Tags and offices have no fixed meaning for a colour, so this palette is walked
// in order. Two rows next to each other never get the same colour.
const BAR_PALETTE = [
  'var(--brand-700)',
  'var(--status-review-fg)',
  'var(--status-info-fg)',
  'var(--status-resolved-fg)',
  'var(--status-closed-fg)',
  'var(--brand-500)',
];

const paletteColor = (index) => BAR_PALETTE[index % BAR_PALETTE.length];

export default function DashboardPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const focusInvite = searchParams.get('invite');
  const [stats, setStats] = useState(null);
  const [error, setError] = useState('');
  const [statsError, setStatsError] = useState('');
  const [invitesError, setInvitesError] = useState('');
  // A failed chart must not take the rest of the dashboard with it.
  const [trendError, setTrendError] = useState('');
  // Invitations addressed to this office. They have to be actionable here: the
  // report is not readable until the office accepts, so its own detail page
  // cannot be where the decision is made.
  const [invites, setInvites] = useState([]);
  const [deciding, setDeciding] = useState(null);
  const [range, setRange] = useState('this_month');
  const [trend, setTrend] = useState(null);
  const [exporting, setExporting] = useState(false);

  const load = async () => {
    const result = await api('/api/reports/stats/');
    if (result.ok) {
      setStats(result.data);
      setStatsError('');
    } else {
      setStatsError(errorMessage(result.data, 'Could not load statistics.'));
    }
    const inbox = await api('/api/reports/staff/coordination/?direction=incoming');
    if (inbox.ok) {
      setInvites(inbox.data.results || []);
      setInvitesError('');
    } else {
      setInvitesError(errorMessage(inbox.data, 'Could not load coordination requests.'));
    }
  };

  useEffect(() => {
    load();
  }, []);

  // The chart asks the API for the same period the reader picked; nothing is
  // computed in the browser from a partial page of reports.
  useEffect(() => {
    (async () => {
      const result = await api(`/api/reports/analytics/?period=${range}`);
      if (result.ok) {
        setTrend(result.data);
        setTrendError('');
      } else {
        setTrend(null);
        setTrendError(errorMessage(result.data, 'Could not load the report trend.'));
      }
    })();
  }, [range]);

  const decide = async (row, action) => {
    setDeciding(row.id);
    const result = await api(`/api/reports/staff/coordination/${row.id}/${action}/`, {
      method: 'POST',
      body: {},
    });
    setDeciding(null);
    if (result.ok) {
      setInvites((current) => current.filter((entry) => entry.id !== row.id));
      // Accepting widens this office's scope, so the numbers are stale now.
      load();
    } else {
      setError(errorMessage(result.data, 'Could not answer that coordination request.'));
    }
  };

  if (!stats) {
    // Only the overview itself is allowed to replace the page with an error;
    // the invitations and the chart have their own messages below.
    return (
      <>
        <ErrorBanner message={error || statsError} />
        {!error && !statsError ? <EmptyState>Loading overview…</EmptyState> : null}
      </>
    );
  }

  const maxStatus = Math.max(...stats.by_status.map((item) => item.count), 1);
  const maxType = Math.max(stats.by_type.anonymous || 0, stats.by_type.confidential || 0, 1);
  const maxCategory = Math.max(...stats.by_category.map((item) => item.count), 1);
  const maxPriority = Math.max(...(stats.by_priority || []).map((item) => item.count), 1);
  const maxDepartment = Math.max(
    ...(stats.by_department || []).map((item) => item.count),
    1,
  );

  return (
    <>
      <ErrorBanner message={error || statsError} />
      <ErrorBanner message={invitesError} />

      {invites.length ? (
        <section className="card" style={{ marginBottom: 16 }}>
          <h2>Coordination requests for your office</h2>
          <p className="muted" style={{ fontSize: 12, marginBottom: 10 }}>
            Accepting lets your office read the case and reply to the student. The office that
            invited you stays responsible for it.
          </p>
          <div className="stack">
            {invites.map((row) => (
              <div
                className={`queue-row${String(row.report_id) === focusInvite ? ' queue-row-focus' : ''}`}
                key={row.id}
              >
                <span className="queue-copy">
                  <strong>
                    {row.report_reference} · {row.report_title}
                  </strong>
                  <span className="muted tiny">
                    Asked by {row.requested_by_name || 'the responsible office'} · {row.reason}
                  </span>
                </span>
                <span className="row" style={{ gap: 6 }}>
                  <button
                    className="btn small"
                    type="button"
                    disabled={deciding === row.id}
                    onClick={() => decide(row, 'accept')}
                    title={
                      deciding === row.id
                        ? 'Saving the decision…'
                        : 'Accept coordination for this report'
                    }
                  >
                    Accept
                  </button>
                  <button
                    className="btn ghost small"
                    type="button"
                    disabled={deciding === row.id}
                    onClick={() => decide(row, 'decline')}
                    title={
                      deciding === row.id
                        ? 'Saving the decision…'
                        : 'Decline coordination for this report'
                    }
                  >
                    Decline
                  </button>
                </span>
              </div>
            ))}
          </div>
        </section>
      ) : null}

      <div className="stat-strip six">
        <StatCard
          label="Total in scope"
          value={stats.total}
          hint="Reports your office may see"
          to="/reports?reset=1"
          // A deeper lavender than Open, with the same dark left accent, so the
          // headline total stands out and still belongs to the strip.
          tone="total"
        />
        <StatCard
          label="Open"
          value={stats.open}
          hint="Not resolved or closed"
          to={`/reports?status=${OPEN_STATUSES}`}
          tone="neutral"
        />
        <StatCard
          label="Awaiting reply"
          value={stats.awaiting_reply}
          hint="Student message not read yet"
          to="/reports?awaiting_reply=true"
          tone="warning"
        />
        <StatCard
          label="Staff involved"
          value={stats.staff_involved || 0}
          hint="Flagged with a staff member"
          to="/reports?staff_involved=true"
          tone="info"
        />
        <StatCard
          label="Resolved"
          value={stats.resolved}
          hint="Resolved, not yet closed"
          to="/reports?status=resolved"
          tone="positive"
        />
        <StatCard
          label="Overdue reply"
          value={stats.overdue_response || 0}
          hint="Past the first-response target"
          to="/reports?overdue=response"
          tone="danger"
        />
      </div>

      <section className="card trend-card">
        <div className="trend-card-head">
          <div>
            <h2>Reports over time</h2>
            <p className="muted">
              {trend?.range_label || 'Loading'} · counted on the day each report was submitted
            </p>
          </div>
          <div className="row">
            <label className="field inline">
              <span className="sr-only">Period</span>
              <select
                className="input"
                value={range}
                onChange={(event) => setRange(event.target.value)}
              >
                <option value="this_week">This week</option>
                <option value="this_month">This month</option>
                <option value="last_month">Last month</option>
                <option value="this_year">This year</option>
                <option value="all_time">All time</option>
              </select>
            </label>
            <button className="btn ghost small" type="button" onClick={() => setExporting(true)}>
              <Icon name="download" size={15} /> Export
            </button>
          </div>
        </div>
        {trendError ? (
          <ErrorBanner message={trendError} />
        ) : trend ? (
          <>
            <TrendChart points={trend.points} label={trend.range_label} />
            <p className="muted trend-note">
              {trend.summary.total} reports in this period
              {trend.summary.change_percent === null
                ? ''
                : ` · ${trend.summary.change_percent > 0 ? 'up' : trend.summary.change_percent < 0 ? 'down' : 'flat'} ${Math.abs(trend.summary.change_percent)}% between the two halves`}
              . Exports include this graph for the chosen range.
            </p>
          </>
        ) : (
          <p className="muted">Loading the report trend…</p>
        )}
      </section>

      <div className="cols">
        <section className="card">
          <h2>Reports by status</h2>
          {stats.by_status.map((item) => (
            <Link className="bar-row link" key={item.status} to={`/reports?status=${item.status}`}>
              <span className="muted">{item.label}</span>
              <div className="bar">
                <span
                  style={{
                    width: `${(item.count / maxStatus) * 100}%`,
                    background: STATUS_BAR_COLORS[item.status] || 'var(--brand-600)',
                  }}
                />
              </div>
              <strong style={{ textAlign: 'right' }}>{item.count}</strong>
            </Link>
          ))}

          <h2 style={{ marginTop: 20 }}>Reports by type</h2>
          {[
            { key: 'anonymous', label: 'Anonymous' },
            { key: 'confidential', label: 'Confidential' },
          ].map((row) => {
            const count = stats.by_type[row.key] || 0;
            return (
              <Link
                className="bar-row link"
                key={row.key}
                to={`/reports?report_type=${row.key}`}
              >
                <span className="muted">{row.label}</span>
                <div className="bar">
                  <span
                    style={{
                      width: `${(count / maxType) * 100}%`,
                      background: TYPE_BAR_COLORS[row.key],
                    }}
                  />
                </div>
                <strong style={{ textAlign: 'right' }}>{count}</strong>
              </Link>
            );
          })}

          {stats.by_priority?.length ? (
            <>
              {/* Priority is set on every report (normal by default) and is the
                  only place that shows how urgent the open work is. It sits
                  under Reports by type to fill the unused space here. */}
              <h2 style={{ marginTop: 20 }}>Reports by priority</h2>
              {stats.by_priority.map((item, index) => (
                <Link
                  className="bar-row link"
                  key={item.priority}
                  to={`/reports?priority=${item.priority}`}
                >
                  <span className="muted">{item.label}</span>
                  <div className="bar">
                    <span
                      style={{
                        width: `${(item.count / maxPriority) * 100}%`,
                        background:
                          PRIORITY_BAR_COLORS[item.priority] || paletteColor(index),
                      }}
                    />
                  </div>
                  <strong style={{ textAlign: 'right' }}>{item.count}</strong>
                </Link>
              ))}
            </>
          ) : null}
        </section>

        <section className="card">
          <h2>Reports by tag</h2>
          {stats.by_category.length === 0 ? (
            <EmptyState>No reports yet.</EmptyState>
          ) : (
            stats.by_category.map((item, index) => (
              <Link
                className="bar-row link"
                key={item.name}
                to={`/reports?category=${encodeURIComponent(item.slug || item.name)}`}
              >
                <span className="muted" title={item.name}>
                  {item.name.length > 18 ? `${item.name.slice(0, 18)}…` : item.name}
                </span>
                <div className="bar">
                  <span
                    style={{
                      width: `${(item.count / maxCategory) * 100}%`,
                      background: paletteColor(index),
                    }}
                  />
                </div>
                <strong style={{ textAlign: 'right' }}>{item.count}</strong>
              </Link>
            ))
          )}

          {stats.by_department?.length ? (
            <>
              <h2 style={{ marginTop: 20 }}>Reports by responsible office</h2>
              {stats.by_department.map((item, index) => {
                const row = (
                  <>
                    <span className="muted" title={item.label}>
                      {item.label}
                    </span>
                    <div className="bar">
                      <span
                        style={{
                          width: `${(item.count / maxDepartment) * 100}%`,
                          background: paletteColor(index + 1),
                        }}
                      />
                    </div>
                    <strong style={{ textAlign: 'right' }}>{item.count}</strong>
                  </>
                );
                return item.department ? (
                  <Link
                    className="bar-row link"
                    key={item.department}
                    to={`/reports?department=${encodeURIComponent(item.department)}`}
                  >
                    {row}
                  </Link>
                ) : (
                  <div className="bar-row" key="unrouted">
                    {row}
                  </div>
                );
              })}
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
              { key: 'tags', label: 'Tags' },
              { key: 'department', label: 'Office' },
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
                <td className="muted">
                  {(report.categories || []).map((category) => category.name).join(', ')}
                </td>
                <td className="muted">{report.department_name}</td>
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

      {exporting ? (
        <ExportDialog
          open
          defaultKind="dashboard"
          initialPeriod={range}
          onClose={() => setExporting(false)}
        />
      ) : null}
    </>
  );
}
