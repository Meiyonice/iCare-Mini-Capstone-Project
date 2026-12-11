import { useEffect, useState } from 'react';

import { api, errorMessage } from '../api/client';
import { PERIOD_OPTIONS, periodRange } from '../lib/periods';
import DataTable from './DataTable';
import ExportDialog from './ExportDialog';
import Icon from './Icon';
import Tooltip from './Tooltip';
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

// Metadata is stored as the codes the API uses ("under_review", "personnel",
// true). Show the same words the rest of iCare uses, so the trail reads
// without a decoder.
const KEY_LABELS = {
  actor_redacted: 'reporter identity hidden',
  access_expires_at: 'access expires',
  student_id: 'student ID',
  is_escalation: 'escalated',
  is_active: 'active',
  from_user: 'from account',
  to_user: 'to account',
  pk: 'record ID',
  owning_department: 'responsible office',
  department: 'office',
  staff_involved: 'staff involved',
};

const STATUS_LABELS = {
  submitted: 'Submitted',
  under_review: 'Under review',
  in_progress: 'In progress',
  awaiting_info: 'Awaiting additional information',
  resolved: 'Resolved',
  closed: 'Closed',
};

const ROLE_LABELS = {
  student: 'Student',
  personnel: 'Department personnel',
  admin: 'Administrator',
};

const TYPE_LABELS = { anonymous: 'Anonymous', confidential: 'Confidential' };
const PRIORITY_LABELS = { low: 'Low', normal: 'Normal', high: 'High', critical: 'Critical' };

function labelsFor(key) {
  if (key.includes('status')) return STATUS_LABELS;
  if (key === 'role' || key.endsWith('_role')) return ROLE_LABELS;
  if (key.includes('report_type')) return TYPE_LABELS;
  if (key.includes('priority')) return PRIORITY_LABELS;
  return null;
}

function keyLabel(key) {
  return KEY_LABELS[key] || key.replace(/_/g, ' ');
}

function codeLabel(value) {
  return value.replace(/_/g, ' ');
}

function valueLabel(key, value) {
  if (typeof value === 'boolean') return value ? 'yes' : 'no';
  if (value === null || value === '') return 'none';
  // Timestamps are stored as ISO strings; show them the way the rest of the
  // dashboard shows a date instead of the raw machine value.
  if (typeof value === 'string' && /^\d{4}-\d{2}-\d{2}T/.test(value)) {
    const date = new Date(value);
    if (!Number.isNaN(date.getTime())) {
      return date.toLocaleString('en-US', {
        month: 'short',
        day: 'numeric',
        year: 'numeric',
        hour: 'numeric',
        minute: '2-digit',
      });
    }
  }
  const labels = labelsFor(key);
  return labels?.[value] || String(value);
}

/**
 * One readable line per metadata field. Nested snapshots ("before"/"after")
 * used to render as "[object Object]"; they are flattened instead so a change
 * such as a role edit can actually be read.
 */
function detailLines(metadata) {
  if (!metadata || Object.keys(metadata).length === 0) return [];
  const lines = [];
  // `label` is what the line says; `key` stays the leaf field name so nested
  // values (before/after role) are translated with the right vocabulary.
  const add = (label, key, value) => {
    if (Array.isArray(value)) {
      const items = value.map((item) =>
        typeof item === 'string' ? codeLabel(item) : String(item),
      );
      lines.push(`${label}: ${items.length ? items.join(', ') : 'none'}`);
      return;
    }
    if (value && typeof value === 'object') {
      const entries = Object.entries(value);
      if (entries.length === 0) {
        lines.push(`${label}: none`);
        return;
      }
      entries.forEach(([childKey, childValue]) =>
        add(`${label} ${keyLabel(childKey)}`, childKey, childValue),
      );
      return;
    }
    lines.push(`${label}: ${valueLabel(key, value)}`);
  };
  Object.entries(metadata).forEach(([key, value]) => add(keyLabel(key), key, value));
  return lines;
}

// Coordinators see the operational report trail only; the server enforces the
// same rule, so these controls just avoid offering filters that do nothing.
const REPORT_ACTIONS = [
  ['', 'All report activity'],
  ['report.', 'Reports'],
];

// The details column fits roughly this much before it clips at its normal
// width; anything longer gets a tooltip so the remainder is still readable.
const CLIPPED_AT = 30;

export default function LogTable({
  endpoint,
  showCategory = false,
  restricted = false,
  emptyLabel = 'No entries match this filter.',
  // When set, an Export button opens the shared export dialog for this data set.
  exportKind = '',
}) {
  const [exporting, setExporting] = useState(false);
  const [logs, setLogs] = useState([]);
  const [count, setCount] = useState(0);
  const [page, setPage] = useState(1);
  const [searchInput, setSearchInput] = useState('');
  const [search, setSearch] = useState('');
  const [action, setAction] = useState('');
  const [category, setCategory] = useState('');
  const [period, setPeriod] = useState('all_time');
  const [customFrom, setCustomFrom] = useState('');
  const [customTo, setCustomTo] = useState('');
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
      const range = periodRange(period, customFrom, customTo);
      const params = new URLSearchParams({ page: String(page) });
      if (search) params.set('search', search);
      if (action) params.set('action', action);
      if (category) params.set('category', category);
      if (range.from) params.set('date_from', range.from);
      if (range.to) params.set('date_to', range.to);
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
  }, [endpoint, page, search, action, category, period, customFrom, customTo]);

  const pages = Math.max(Math.ceil(count / 50), 1);
  const activeFilters =
    (searchInput.trim() ? 1 : 0) +
    (action ? 1 : 0) +
    (category ? 1 : 0) +
    (period !== 'all_time' ? 1 : 0);

  const resetFilters = () => {
    setSearchInput('');
    setSearch('');
    setAction('');
    setCategory('');
    setPeriod('all_time');
    setCustomFrom('');
    setCustomTo('');
    setPage(1);
  };

  return (
    <>
      <div className="filter-bar">
        <div className="search-box">
          <input
            className="input"
            placeholder="Search action, person, target, IP or details…"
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
        <label className="date-filter period-filter">
          {/* The selected range names itself, so a visible label only pushed
              the bar sideways. Screen readers still announce it. */}
          <span className="sr-only">Period</span>
          <select
            className="select"
            aria-label="Time period"
            value={period}
            onChange={(event) => {
              setPeriod(event.target.value);
              setPage(1);
            }}
          >
            {PERIOD_OPTIONS.map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        {period === 'custom' ? (
          <>
            <label className="date-filter">
              <span>From</span>
              <input
                type="date"
                className="input"
                value={customFrom}
                max={customTo || undefined}
                onChange={(event) => {
                  setCustomFrom(event.target.value);
                  setPage(1);
                }}
              />
            </label>
            <label className="date-filter">
              <span>To</span>
              <input
                type="date"
                className="input"
                value={customTo}
                min={customFrom || undefined}
                onChange={(event) => {
                  setCustomTo(event.target.value);
                  setPage(1);
                }}
              />
            </label>
          </>
        ) : null}
        <button
          type="button"
          className="btn ghost small"
          onClick={resetFilters}
          disabled={activeFilters === 0}
          title={
            activeFilters
              ? `Reset ${activeFilters} filter${activeFilters === 1 ? '' : 's'}`
              : 'No filters applied'
          }
        >
          <Icon name="restore" size={14} /> Reset filters
        </button>
        {exportKind ? (
          <button
            type="button"
            className="btn ghost small"
            onClick={() => setExporting(true)}
          >
            <Icon name="download" size={14} /> Export
          </button>
        ) : null}
      </div>

      {exportKind && exporting ? (
        <ExportDialog
          open
          defaultKind={exportKind}
          initialPeriod={period}
          initialFrom={customFrom}
          initialTo={customTo}
          initialSearch={search}
          onClose={() => setExporting(false)}
        />
      ) : null}

      <ErrorBanner message={error} />
      {restricted ? (
        <p className="muted tiny log-scope-note">
          Showing report workflow events — report creation, status and priority changes,
          routing, coordination and case communication. Account and security events
          remain with administrators.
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
              const lines = detailLines(entry.metadata);
              const summary = lines.join(' · ');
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
                  <td className="muted log-details">
                    {lines.length === 0 ? (
                      '—'
                    ) : summary.length > CLIPPED_AT ? (
                      <Tooltip label={lines.join('\n')}>{summary}</Tooltip>
                    ) : (
                      summary
                    )}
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
