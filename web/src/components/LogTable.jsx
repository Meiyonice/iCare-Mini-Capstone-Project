import { useEffect, useState } from 'react';

import { api, errorMessage } from '../api/client';
import DataTable from './DataTable';
import { EmptyState, ErrorBanner } from './ui';

const ACTIONS = [
  ['', 'All actions'],
  ['auth.', 'Authentication'],
  ['report.', 'Reports'],
  ['user.', 'Accounts'],
  ['role.', 'Roles'],
  ['category.', 'Categories'],
  ['settings.', 'Settings'],
  ['attachment.', 'Attachments'],
];

const CATEGORIES = [
  ['', 'All categories'],
  ['security', 'Security / authentication'],
  ['account', 'Account management'],
  ['report', 'Report activity'],
  ['system', 'System configuration'],
];

const CATEGORY_TONES = {
  security: ['#fbe2e0', '#b3261e'],
  account: ['#e6d9fb', '#5c3598'],
  report: ['#d8e6fb', '#2d5590'],
  system: ['#ded7e6', '#4a4354'],
};

function formatTime(value) {
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? '—'
    : date.toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit', second: '2-digit' });
}

function details(metadata) {
  if (!metadata || Object.keys(metadata).length === 0) return '—';
  return Object.entries(metadata)
    .map(([key, value]) => `${key.replace(/_/g, ' ')}: ${Array.isArray(value) ? value.join(', ') : value}`)
    .join(' · ');
}

// Coordinators see the operational report trail only; the server enforces the
// same rule, so these controls just avoid offering filters that do nothing.
const REPORT_ACTIONS = [
  ['', 'All report activity'],
  ['report.', 'Reports'],
];

export default function LogTable({
  endpoint,
  showCategory = false,
  restricted = false,
  emptyLabel = 'No entries match this filter.',
}) {
  const [logs, setLogs] = useState([]);
  const [count, setCount] = useState(0);
  const [page, setPage] = useState(1);
  const [searchInput, setSearchInput] = useState('');
  const [search, setSearch] = useState('');
  const [action, setAction] = useState('');
  const [category, setCategory] = useState('');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    const timer = setTimeout(() => {
      setSearch(searchInput);
      setPage(1);
    }, 350);
    return () => clearTimeout(timer);
  }, [searchInput]);

  useEffect(() => {
    let active = true;
    (async () => {
      setLoading(true);
      const params = new URLSearchParams({ page: String(page) });
      if (search) params.set('search', search);
      if (action) params.set('action', action);
      if (category) params.set('category', category);
      if (dateFrom) params.set('date_from', dateFrom);
      if (dateTo) params.set('date_to', dateTo);
      const result = await api(`${endpoint}?${params.toString()}`);
      if (!active) return;
      if (result.ok) {
        setLogs(result.data.results);
        setCount(result.data.count);
        setError('');
      } else {
        setError(errorMessage(result.data, 'Could not load the log.'));
      }
      setLoading(false);
    })();
    return () => {
      active = false;
    };
  }, [endpoint, page, search, action, category, dateFrom, dateTo]);

  const pages = Math.max(Math.ceil(count / 50), 1);

  return (
    <>
      <div className="filter-bar">
        <div className="search-box">
          <input
            className="input"
            placeholder="Search action, person, target or IP…"
            value={searchInput}
            onChange={(event) => setSearchInput(event.target.value)}
          />
        </div>
        <select
          className="select"
          value={action}
          onChange={(event) => {
            setAction(event.target.value);
            setPage(1);
          }}
        >
          {(restricted ? REPORT_ACTIONS : ACTIONS).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
        {showCategory && !restricted ? (
          <select
            className="select"
            value={category}
            onChange={(event) => {
              setCategory(event.target.value);
              setPage(1);
            }}
          >
            {CATEGORIES.map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        ) : null}
        <label className="date-filter">
          <span>From</span>
          <input
            type="date"
            className="input"
            value={dateFrom}
            onChange={(event) => {
              setDateFrom(event.target.value);
              setPage(1);
            }}
          />
        </label>
        <label className="date-filter">
          <span>To</span>
          <input
            type="date"
            className="input"
            value={dateTo}
            onChange={(event) => {
              setDateTo(event.target.value);
              setPage(1);
            }}
          />
        </label>
      </div>

      <ErrorBanner message={error} />
      {restricted ? (
        <p className="muted tiny log-scope-note">
          Showing report workflow events — report creation, status changes, assignment,
          escalation and case communication. Account and security events remain with
          administrators.
        </p>
      ) : null}

      {loading ? (
        <EmptyState>Loading log…</EmptyState>
      ) : logs.length === 0 ? (
        <EmptyState>{emptyLabel}</EmptyState>
      ) : (
        <>
          <DataTable
            minWidth={880}
            maxHeight="66vh"
            groupByDate
            dateKey="created_at"
            columns={[
              { key: 'when', label: 'Time' },
              { key: 'action', label: 'Action' },
              { key: 'actor', label: 'Actor' },
              { key: 'target', label: 'Target' },
              { key: 'details', label: 'Details' },
              { key: 'ip', label: 'IP' },
            ]}
            rows={logs}
            renderRow={(entry) => {
              const tone = CATEGORY_TONES[entry.category] || CATEGORY_TONES.system;
              return (
                <tr key={entry.id} style={{ cursor: 'default' }}>
                  <td className="muted nowrap">{formatTime(entry.created_at)}</td>
                  <td>
                    <div className="log-action">
                      <code>{entry.action}</code>
                      {showCategory ? (
                        <span className="pill" style={{ background: tone[0], color: tone[1] }}>
                          {entry.category}
                        </span>
                      ) : null}
                    </div>
                  </td>
                  <td>{entry.actor_name}</td>
                  <td className="muted nowrap">
                    {entry.target_type}
                    {entry.target_id ? ` #${entry.target_id}` : ''}
                  </td>
                  <td className="muted log-details" title={details(entry.metadata)}>
                    {details(entry.metadata)}
                  </td>
                  <td className="muted nowrap">{entry.ip_address || '—'}</td>
                </tr>
              );
            }}
          />

          <div className="pagination">
            <span>
              {count} entr{count === 1 ? 'y' : 'ies'} · page {page} of {pages}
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
