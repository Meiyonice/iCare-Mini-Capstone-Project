import { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';

import { api, errorMessage } from '../api/client';
import { useAuth } from '../auth/AuthContext';
import DataTable from '../components/DataTable';
import ExportDialog from '../components/ExportDialog';
import Icon from '../components/Icon';
import { EmptyState, ErrorBanner, PriorityPill, StatusPill, TypePill, formatDate } from '../components/ui';
import { readFilters, writeFilters } from '../preferences';

const STATUSES = [
  ['', 'All statuses'],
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
  department: '',
  date_from: '',
  date_to: '',
  search: '',
};

// The filters most reports are narrowed with stay on the first row; these are
// opened on request so the bar is not seven controls wide on every visit.
const ADVANCED = ['priority', 'report_type', 'department', 'date_from', 'date_to'];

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
  // A dashboard card opens this page with one exact filter set (for example
  // ?assigned_to=unassigned), so the list matches the number that was clicked.
  // The URL wins over a remembered filter and unknown keys are ignored.
  const [initialFilters] = useState(() => {
    const restored = { ...BLANK, ...(readFilters('reports') || {}) };
    Object.keys(BLANK).forEach((key) => {
      const value = searchParams.get(key);
      if (value) restored[key] = value;
    });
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

  useEffect(() => {
    let active = true;
    // A local request usually finishes well under 150 ms. Waiting before
    // showing anything avoids a skeleton that appears for one frame and is
    // immediately replaced by the table (or the empty state).
    const timer = setTimeout(() => {
      if (active) setShowLoading(true);
    }, 150);
    (async () => {
      const params = new URLSearchParams();
      Object.entries(filters).forEach(([key, value]) => {
        if (value) params.set(key, value);
      });
      params.set('page', String(page));
      const result = await api(`/api/reports/staff/?${params.toString()}`);
      if (!active) return;
      if (result.ok) {
        setData(result.data);
        setError('');
      } else {
        setError(errorMessage(result.data, 'Could not load reports.'));
        setData((current) => current || { count: 0, results: [] });
      }
      setShowLoading(false);
      clearTimeout(timer);
    })();
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [filters, page]);

  const pages = useMemo(() => Math.max(Math.ceil((data?.count || 0) / 20), 1), [data?.count]);
  const activeFilters = Object.entries(filters).filter(([, value]) => value).length;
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
        {activeFilters ? (
          <button type="button" className="btn ghost small" onClick={reset}>
            Clear {activeFilters} filter{activeFilters === 1 ? '' : 's'}
          </button>
        ) : null}
        <button
          type="button"
          className="btn ghost small"
          onClick={() => setExporting(true)}
        >
          <Icon name="download" size={14} /> Export
        </button>
      </div>

      {exporting ? (
        <ExportDialog open defaultKind="reports" onClose={() => setExporting(false)} />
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
            <option value="">Both types</option>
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
          <label className="date-filter">
            <span>From</span>
            <input
              type="date"
              className="input"
              value={filters.date_from}
              onChange={(event) => update('date_from', event.target.value)}
            />
          </label>
          <label className="date-filter">
            <span>To</span>
            <input
              type="date"
              className="input"
              value={filters.date_to}
              onChange={(event) => update('date_to', event.target.value)}
            />
          </label>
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
