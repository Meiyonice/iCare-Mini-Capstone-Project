import { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';

import { api, errorMessage } from '../api/client';
import { EmptyState, ErrorBanner, StatusPill, TypePill, formatDate } from '../components/ui';

const STATUSES = [
  ['', 'All statuses'],
  ['submitted', 'Submitted'],
  ['under_review', 'In Review'],
  ['in_progress', 'In Progress'],
  ['awaiting_info', 'Awaiting Information'],
  ['resolved', 'Resolved'],
  ['closed', 'Closed'],
];

export default function ReportsPage() {
  const navigate = useNavigate();
  const [categories, setCategories] = useState([]);
  const [filters, setFilters] = useState({
    status: '',
    category: '',
    report_type: '',
    assigned: '',
    search: '',
  });
  const [searchInput, setSearchInput] = useState('');
  const [page, setPage] = useState(1);
  const [data, setData] = useState({ count: 0, results: [] });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    (async () => {
      const result = await api('/api/reports/categories/');
      if (result.ok) setCategories(result.data);
    })();
  }, []);

  useEffect(() => {
    const timer = setTimeout(() => {
      setFilters((current) => ({ ...current, search: searchInput }));
      setPage(1);
    }, 350);
    return () => clearTimeout(timer);
  }, [searchInput]);

  useEffect(() => {
    let active = true;
    (async () => {
      setLoading(true);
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
      }
      setLoading(false);
    })();
    return () => {
      active = false;
    };
  }, [filters, page]);

  const pages = useMemo(() => Math.max(Math.ceil(data.count / 20), 1), [data.count]);

  const update = (key, value) => {
    setFilters((current) => ({ ...current, [key]: value }));
    setPage(1);
  };

  return (
    <>
      <div className="filters">
        <input
          className="input"
          placeholder="Search reference, title or text…"
          value={searchInput}
          onChange={(event) => setSearchInput(event.target.value)}
        />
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
          <option value="">All categories</option>
          {categories.map((category) => (
            <option key={category.id} value={category.slug}>
              {category.name}
            </option>
          ))}
        </select>
        <select
          className="select"
          value={filters.report_type}
          onChange={(event) => update('report_type', event.target.value)}
        >
          <option value="">Both types</option>
          <option value="anonymous">Anonymous</option>
          <option value="confidential">Confidential</option>
        </select>
        <select
          className="select"
          value={filters.assigned}
          onChange={(event) => update('assigned', event.target.value)}
        >
          <option value="">Any assignment</option>
          <option value="me">Assigned to me</option>
          <option value="unassigned">Unassigned</option>
        </select>
      </div>

      <ErrorBanner message={error} />

      {loading ? (
        <EmptyState>Loading reports…</EmptyState>
      ) : data.results.length === 0 ? (
        <EmptyState>No reports match these filters.</EmptyState>
      ) : (
        <>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Reference</th>
                  <th>Title</th>
                  <th>Category</th>
                  <th>Type</th>
                  <th>Reporter</th>
                  <th>Status</th>
                  <th>Assigned</th>
                  <th>Received</th>
                </tr>
              </thead>
              <tbody>
                {data.results.map((report) => (
                  <tr key={report.id} onClick={() => navigate(`/reports/${report.id}`)}>
                    <td className="mono">{report.reference}</td>
                    <td>{report.title}</td>
                    <td className="muted">{report.category?.name}</td>
                    <td>
                      <TypePill type={report.report_type} />
                    </td>
                    <td className="muted">{report.reporter?.label}</td>
                    <td>
                      <StatusPill status={report.status} label={report.status_label} />
                    </td>
                    <td className="muted">{report.assigned_to_name || '—'}</td>
                    <td className="muted">{formatDate(report.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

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
