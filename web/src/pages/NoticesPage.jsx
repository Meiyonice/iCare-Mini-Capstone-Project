import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';

import { api, errorMessage } from '../api/client';
import Icon from '../components/Icon';
import { EmptyState, ErrorBanner, formatDateTime } from '../components/ui';

/**
 * Staff and coordinator view of administrator announcements.
 *
 * The API already scopes this list to the signed-in account's audience, so the
 * page renders exactly what that person may read. Composing, publishing and
 * revoking stay on the administrator's Announcements page.
 */
export default function NoticesPage() {
  const [data, setData] = useState(null);
  const [page, setPage] = useState(1);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    (async () => {
      const result = await api(`/api/announcements/?page=${page}`);
      if (!active) return;
      if (result.ok) {
        setData(result.data);
        setError('');
      } else {
        setError(errorMessage(result.data, 'Could not load announcements.'));
      }
    })();
    return () => {
      active = false;
    };
  }, [page]);

  const pages = useMemo(() => Math.max(Math.ceil((data?.count || 0) / 20), 1), [data?.count]);

  return (
    <>
      <p className="muted tiny page-intro">
        Notices that administrators send to staff and coordinators are kept here. Each one is
        also delivered to your notification bell, and archived notices stay readable.
      </p>

      <ErrorBanner message={error} />

      {data === null ? (
        <EmptyState>Loading announcements…</EmptyState>
      ) : data.results.length === 0 ? (
        <EmptyState>
          No announcements have been sent to you yet. Notices for staff or coordinators will
          appear here.
        </EmptyState>
      ) : (
        <div className="announcement-list">
          {data.results.map((item) => (
            <article
              className={`card announcement-row${
                item.kind === 'maintenance' ? ' maintenance' : ''
              }`}
              key={item.id}
            >
              <div className="announcement-row-head">
                <span
                  className={`pill announcement-kind${
                    item.kind === 'maintenance' ? ' maintenance' : ''
                  }`}
                >
                  <Icon name={item.kind === 'maintenance' ? 'activity' : 'megaphone'} size={12} />
                  {item.kind_label}
                </span>
                <span className="muted tiny">{formatDateTime(item.published_at)}</span>
              </div>

              <Link className="announcement-title" to={`/announcements/${item.id}`}>
                {item.title}
              </Link>
              <p className="announcement-preview">{item.body}</p>

              <div className="announcement-row-foot">
                <span className="muted tiny">
                  Sent by {item.created_by_name || 'an administrator'}
                </span>
                <Link className="btn ghost small" to={`/announcements/${item.id}`}>
                  Read notice
                </Link>
              </div>
            </article>
          ))}
        </div>
      )}

      {data && data.results.length > 0 && pages > 1 ? (
        <div className="pagination">
          <span>
            {data.count} announcement{data.count === 1 ? '' : 's'} · page {page} of {pages}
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
      ) : null}
    </>
  );
}
