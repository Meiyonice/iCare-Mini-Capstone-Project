import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';

import { api, errorMessage } from '../api/client';
import { useAuth } from '../auth/AuthContext';
import DataTable from '../components/DataTable';
import ExportDialog from '../components/ExportDialog';
import Icon from '../components/Icon';
import { EmptyState, ErrorBanner, PriorityPill, StatusPill, TypePill, formatDate } from '../components/ui';
import { PERIOD_OPTIONS, periodRange } from '../lib/periods';
import { useLiveRefresh } from '../lib/useLiveRefresh';
import { readFilters, writeFilters } from '../preferences';

const STATUSES = [
  ['', 'All statuses'],
  [
    'submitted,under_review,in_progress,awaiting_info',
    'Open (not resolved or closed)',
  ],
  ['submitted', 'Submitted'],
  ['under_review', 'Under review'],
  ['in_progress', 'In progress'],
  ['awaiting_info', 'Awaiting information'],
  ['resolved', 'Resolved'],
  ['closed', 'Closed'],
];

const BLANK = {
  status: '',
  priority: '',
  category: '',
  report_type: '',
  staff_involved: '',
  awaiting_reply: '',
  overdue: '',
  department: '',
  // "all_time" is the empty state, so the period select reads as a period and
  // not as an extra filter that happens to be blank.
  period: '',
  date_from: '',
  date_to: '',
  search: '',
};

// The filters most reports are narrowed with stay on the first row; these are
// opened on request so the bar is not seven controls wide on every visit.
const ADVANCED = [
  'priority',
  'report_type',
  'staff_involved',
  'awaiting_reply',
  'overdue',
  'department',
  'period',
  'date_from',
  'date_to',
];

function formatTime(value) {
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? '—'
    : date.toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' });
}

export default function ReportsPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const { isAdmin } = useAuth();
  const [categories, setCategories] = useState([]);
  const [departments, setDepartments] = useState([]);
  const [initialFilters] = useState(() => {
    // A dashboard card opens this page with one exact filter set (for example
    // ?awaiting_reply=true). Those links must not inherit a remembered filter
    // such as status=resolved, or the list would not match the number clicked.
    // A URL with any known filter starts clean; a plain /reports restores what
    // the person was last looking at, and ?reset=1 clears everything.
    const fromUrl = {};
    Object.keys(BLANK).forEach((key) => {
      const value = searchParams.get(key);
      if (value) fromUrl[key] = value;
    });
    if (searchParams.get('reset') === '1') return { ...BLANK };
    const restored = Object.keys(fromUrl).length
      ? { ...BLANK, ...fromUrl }
      : { ...BLANK, ...(readFilters('reports') || {}) };
    // An older saved filter (or a bookmarked link) still carries From/To dates;
    // show them as a custom period instead of an empty period control.
    if (!restored.period && (restored.date_from || restored.date_to)) {
      restored.period = 'custom';
    }
    return restored;
  });
  const [filters, setFilters] = useState(initialFilters);
  const [searchInput, setSearchInput] = useState(initialFilters.search || '');
  const [showAdvanced, setShowAdvanced] = useState(() =>
    ADVANCED.some((key) => Boolean(initialFilters[key])),
  );
  const [page, setPage] = useState(1);
  const [data, setData] = useState(null);
  const [showLoading, setShowLoading] = useState(true);
  const [error, setError] = useState('');
  const [exporting, setExporting] = useState(false);

  useEffect(() => {
    (async () => {
      const result = await api('/api/reports/categories/');
      if (result.ok) setCategories(result.data);
    })();
  }, []);

  // Only an administrator can look across offices; personnel already see one.
  useEffect(() => {
    if (!isAdmin) return;
    (async () => {
      const result = await api('/api/reports/departments/');
      if (result.ok) setDepartments(result.data);
    })();
  }, [isAdmin]);

  useEffect(() => {
    const timer = setTimeout(() => {
      setFilters((current) => {
        // Typing and then landing on the same value should not trigger a second
        // request (which made the table flash its loading state again).
        if (current.search === searchInput) return current;
        return { ...current, search: searchInput };
      });
      setPage(1);
    }, 350);
    return () => clearTimeout(timer);
  }, [searchInput]);

  useEffect(() => {
    writeFilters('reports', filters);
  }, [filters]);

  // One fetch for both the first load and the background refresh, so the list
  // and its counts can never be built from two different queries.
  const fetchReports = useCallback(async () => {
    // The period is turned into the two dates the API filters on, so a
    // preset means exactly the same range here and in an export.
    const range = periodRange(filters.period, filters.date_from, filters.date_to);
    const params = new URLSearchParams();
    Object.entries(filters).forEach(([key, value]) => {
      if (!value || key === 'period' || key === 'date_from' || key === 'date_to') return;
      params.set(key, value);
    });
    if (range.from) params.set('date_from', range.from);
    if (range.to) params.set('date_to', range.to);
    params.set('page', String(page));
    const result = await api(`/api/reports/staff/?${params.toString()}`);
    if (result.ok) {
      setData(result.data);
      setError('');
    } else {
      setError(errorMessage(result.data, 'Could not load reports.'));
      setData((current) => current || { count: 0, results: [] });
    }
    setShowLoading(false);
  }, [filters, page]);

  useEffect(() => {
    // A local request usually finishes well under 150 ms. Waiting before
    // showing anything avoids a skeleton that appears for one frame and is
    // immediately replaced by the table (or the empty state).
    const timer = setTimeout(() => setShowLoading(true), 150);
    // The timer is cleared when the data arrives, so a fast answer never shows
    // a skeleton afterwards.
    fetchReports().finally(() => clearTimeout(timer));
    return () => clearTimeout(timer);
  }, [fetchReports]);

  // New reports and status changes arrive while this page is open.
  useLiveRefresh(fetchReports, { enabled: !exporting });

  const pages = useMemo(() => Math.max(Math.ceil((data?.count || 0) / 20), 1), [data?.count]);
  // Date controls are represented by the concrete range they produce: an empty
  // custom range filters nothing, while one filled bound is a real filter.
  const dateRange = periodRange(filters.period, filters.date_from, filters.date_to);
  const activeFilters =
    Object.entries(filters).filter(
      ([key, value]) =>
        value && key !== 'period' && key !== 'date_from' && key !== 'date_to',
    ).length + (dateRange.from || dateRange.to ? 1 : 0);
  const advancedCount = ADVANCED.filter((key) => filters[key]).length;

  const update = (key, value) => {
    setFilters((current) => ({ ...current, [key]: value }));
    setPage(1);
  };

  const reset = () => {
    setSearchInput('');
    setFilters(BLANK);
    setPage(1);
  };

  return (
    <>
      <div className="filter-bar">
        <div className="search-box">
          <Icon name="search" size={16} />
          <input
            className="input"
            placeholder="Search reference, title or text…"
            value={searchInput}
            onChange={(event) => setSearchInput(event.target.value)}
          />
        </div>
        <select
          className="select"
          value={filters.status}
          onChange={(event) => update('status', event.target.value)}
        >
          {STATUSES.map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
        <select
          className="select"
          value={filters.category}
          onChange={(event) => update('category', event.target.value)}
        >
          <option value="">All tags</option>
          {categories.map((category) => (
            <option key={category.id} value={category.slug}>
              {category.name}
            </option>
          ))}
        </select>
        <button
          type="button"
          className="btn ghost small"
          aria-expanded={showAdvanced}
          aria-controls="reports-advanced-filters"
          onClick={() => setShowAdvanced((value) => !value)}
        >
          <Icon name="filter" size={14} />
          {showAdvanced ? 'Hide filters' : 'More filters'}
          {advancedCount ? ` · ${advancedCount}` : ''}
        </button>
        <button
          type="button"
          className="btn ghost small"
          onClick={reset}
          disabled={activeFilters === 0}
          title={
            activeFilters
              ? `Reset ${activeFilters} filter${activeFilters === 1 ? '' : 's'}`
              : 'No filters applied'
          }
        >
          <Icon name="restore" size={14} /> Reset filters
        </button>
        <button
          type="button"
          className="btn ghost small"
          onClick={() => setExporting(true)}
        >
          <Icon name="download" size={14} /> Export
        </button>
      </div>

      {exporting ? (
        <ExportDialog
          open
          defaultKind="reports"
          initialPeriod={filters.period || 'all_time'}
          initialFrom={filters.date_from}
          initialTo={filters.date_to}
          initialSearch={filters.search}
          initialFilters={{
            status: filters.status,
            priority: filters.priority,
            report_type: filters.report_type,
            staff_involved: filters.staff_involved,
            awaiting_reply: filters.awaiting_reply,
            overdue: filters.overdue,
            department: filters.department,
            category: filters.category,
          }}
          onClose={() => setExporting(false)}
        />
      ) : null}

      {showAdvanced ? (
        <div className="filter-bar advanced" id="reports-advanced-filters">
          <select
            className="select"
            aria-label="Priority"
            value={filters.priority}
            onChange={(event) => update('priority', event.target.value)}
          >
            <option value="">All priorities</option>
            <option value="critical,high">Critical and high</option>
            <option value="critical">Critical</option>
            <option value="high">High</option>
            <option value="normal">Normal</option>
            <option value="low">Low</option>
          </select>
          <select
            className="select"
            aria-label="Report type"
            value={filters.report_type}
            onChange={(event) => update('report_type', event.target.value)}
          >
            <option value="">All report types</option>
            <option value="anonymous">Anonymous</option>
            <option value="confidential">Confidential</option>
          </select>
          <label className="check-filter">
            <input
              type="checkbox"
              checked={filters.staff_involved === 'true'}
              onChange={(event) =>
                update('staff_involved', event.target.checked ? 'true' : '')
              }
            />
            <span>Staff involved only</span>
          </label>
          <label className="check-filter">
            <input
              type="checkbox"
              checked={filters.awaiting_reply === 'true'}
              onChange={(event) =>
                update('awaiting_reply', event.target.checked ? 'true' : '')
              }
            />
            <span>Awaiting reply only</span>
          </label>
          <select
            className="select"
            aria-label="Handling target"
            value={filters.overdue}
            onChange={(event) => update('overdue', event.target.value)}
          >
            <option value="">Any handling time</option>
            <option value="response">Overdue for first reply</option>
            <option value="followup">Overdue for follow-up</option>
          </select>
          {isAdmin ? (
            <select
              className="select"
              aria-label="Responsible office"
              value={filters.department}
              onChange={(event) => update('department', event.target.value)}
            >
              <option value="">All offices</option>
              {departments.map((department) => (
                <option key={department.code} value={department.code}>
                  {department.name}
                </option>
              ))}
            </select>
          ) : null}
          <label className="date-filter period-filter">
            <span className="sr-only">Period</span>
            <select
              className="select"
              aria-label="Time period"
              value={filters.period || 'all_time'}
              onChange={(event) => update('period', event.target.value)}
            >
              {PERIOD_OPTIONS.map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          {filters.period === 'custom' ? (
            <>
              <label className="date-filter">
                <span>From</span>
                <input
                  type="date"
                  className="input"
                  value={filters.date_from}
                  max={filters.date_to || undefined}
                  onChange={(event) => update('date_from', event.target.value)}
                />
              </label>
              <label className="date-filter">
                <span>To</span>
                <input
                  type="date"
                  className="input"
                  value={filters.date_to}
                  min={filters.date_from || undefined}
                  onChange={(event) => update('date_to', event.target.value)}
                />
              </label>
            </>
          ) : null}
        </div>
      ) : null}

      <ErrorBanner message={error} />

      {data === null ? (
        showLoading ? <EmptyState>Loading reports…</EmptyState> : null
      ) : data.results.length === 0 ? (
        <EmptyState>No reports match these filters.</EmptyState>
      ) : (
        <>
          <DataTable
            columns={[
              { key: 'reference', label: 'Reference' },
              { key: 'title', label: 'Title' },
              { key: 'tags', label: 'Tags' },
              { key: 'department', label: 'Responsible office' },
              { key: 'type', label: 'Type' },
              { key: 'priority', label: 'Priority' },
              { key: 'reporter', label: 'Reporter' },
              { key: 'status', label: 'Status' },
              { key: 'received', label: 'Received' },
            ]}
            rows={data.results}
            groupByDate
            dateKey="created_at"
            maxHeight="64vh"
            minWidth={1040}
            renderRow={(report) => (
              <tr
                key={report.id}
                className="row-link"
                onClick={() => navigate(`/reports/${report.id}`)}
              >
                <td className="mono">
                  <Link
                    className="row-ref"
                    to={`/reports/${report.id}`}
                    onClick={(event) => event.stopPropagation()}
                  >
                    {report.reference}
                  </Link>
                  {report.follow_up_of ? (
                    <span
                      className="pill"
                      style={{
                        marginLeft: 6,
                        background: 'var(--lav-100)',
                        color: 'var(--brand-700)',
                      }}
                      title={`Follow-up of ${report.follow_up_of.reference}`}
                    >
                      Follow-up
                    </span>
                  ) : null}
                </td>
                <td>
                  <span className="cell-title">{report.title}</span>
                </td>
                <td className="muted">
                  {(report.categories || []).map((category) => category.name).join(', ')}
                </td>
                <td className="muted">{report.department_name}</td>
                <td>
                  <TypePill type={report.report_type} />
                </td>
                <td>
                  <PriorityPill priority={report.priority} label={report.priority_label} />
                </td>
                <td className="muted">{report.reporter?.label}</td>
                <td>
                  <StatusPill status={report.status} label={report.status_label} />
                </td>
                <td className="muted" title={formatDate(report.created_at)}>
                  {formatTime(report.created_at)}
                </td>
              </tr>
            )}
          />

          <div className="pagination">
            <span>
              {data.count} report{data.count === 1 ? '' : 's'} · page {page} of {pages}
            </span>
            <button
              type="button"
              className="btn ghost small"
              disabled={page <= 1}
              onClick={() => setPage((value) => Math.max(value - 1, 1))}
            >
              Previous
            </button>
            <button
              type="button"
              className="btn ghost small"
              disabled={page >= pages}
              onClick={() => setPage((value) => value + 1)}
            >
              Next
            </button>
          </div>
        </>
      )}
    </>
  );
}
