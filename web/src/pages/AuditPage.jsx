import { useEffect, useState } from 'react';

import { api, errorMessage } from '../api/client';
import { EmptyState, ErrorBanner, formatDateTime } from '../components/ui';

export default function AuditPage() {
  const [logs, setLogs] = useState([]);
  const [count, setCount] = useState(0);
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState('');
  const [action, setAction] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    (async () => {
      setLoading(true);
      const params = new URLSearchParams({ page: String(page) });
      if (search) params.set('search', search);
      if (action) params.set('action', action);
      const result = await api(`/api/audit/?${params.toString()}`);
      if (!active) return;
      if (result.ok) {
        setLogs(result.data.results);
        setCount(result.data.count);
      } else {
        setError(errorMessage(result.data, 'Could not load the audit log.'));
      }
      setLoading(false);
    })();
    return () => {
      active = false;
    };
  }, [page, search, action]);

  const pages = Math.max(Math.ceil(count / 20), 1);

  return (
    <>
      <div className="filters">
        <input
          className="input"
          placeholder="Search action, person or target…"
          value={search}
          onChange={(event) => {
            setSearch(event.target.value);
            setPage(1);
          }}
        />
        <select
          className="select"
          value={action}
          onChange={(event) => {
            setAction(event.target.value);
            setPage(1);
          }}
        >
          <option value="">All actions</option>
          <option value="report">Report events</option>
          <option value="auth">Authentication</option>
          <option value="user">Account management</option>
          <option value="settings">Settings</option>
          <option value="category">Categories</option>
        </select>
      </div>

      <ErrorBanner message={error} />

      {loading ? (
        <EmptyState>Loading audit log…</EmptyState>
      ) : logs.length === 0 ? (
        <EmptyState>No audit entries match this filter.</EmptyState>
      ) : (
        <>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>When</th>
                  <th>Action</th>
                  <th>Actor</th>
                  <th>Target</th>
                  <th>Details</th>
                  <th>IP</th>
                </tr>
              </thead>
              <tbody>
                {logs.map((entry) => (
                  <tr key={entry.id} style={{ cursor: 'default' }}>
                    <td className="muted" style={{ whiteSpace: 'nowrap' }}>
                      {formatDateTime(entry.created_at)}
                    </td>
                    <td>
                      <code style={{ fontSize: 12 }}>{entry.action}</code>
                    </td>
                    <td>{entry.actor_name}</td>
                    <td className="muted">
                      {entry.target_type}
                      {entry.target_id ? ` #${entry.target_id}` : ''}
                    </td>
                    <td className="muted" style={{ maxWidth: 320 }}>
                      {Object.keys(entry.metadata || {}).length
                        ? JSON.stringify(entry.metadata)
                        : '—'}
                    </td>
                    <td className="muted">{entry.ip_address || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="pagination">
            <span>
              {count} entr{count === 1 ? 'y' : 'ies'} · page {page} of {pages}
            </span>
            <button
              className="btn ghost small"
              type="button"
              disabled={page <= 1}
              onClick={() => setPage((value) => Math.max(value - 1, 1))}
            >
              Previous
            </button>
            <button
              className="btn ghost small"
              type="button"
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
