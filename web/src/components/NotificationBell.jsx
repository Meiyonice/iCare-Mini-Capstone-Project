import { useCallback, useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';

import { api, errorMessage } from '../api/client';
import { formatDateTime } from './ui';
import Icon from './Icon';

const POLL_MS = 60_000;

export default function NotificationBell() {
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const [items, setItems] = useState([]);
  const [unread, setUnread] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const wrapRef = useRef(null);

  const loadCount = useCallback(async () => {
    const result = await api('/api/notifications/unread-count/');
    if (result.ok) setUnread(result.data.unread);
  }, []);

  const loadItems = useCallback(async () => {
    setLoading(true);
    const result = await api('/api/notifications/');
    if (result.ok) {
      setItems(result.data.results);
      setError('');
    } else {
      setError(errorMessage(result.data, 'Could not load notifications.'));
    }
    setLoading(false);
  }, []);

  useEffect(() => {
    loadCount();
    const timer = setInterval(loadCount, POLL_MS);
    return () => clearInterval(timer);
  }, [loadCount]);

  useEffect(() => {
    const onClick = (event) => {
      if (wrapRef.current && !wrapRef.current.contains(event.target)) setOpen(false);
    };
    document.addEventListener('mousedown', onClick);
    return () => document.removeEventListener('mousedown', onClick);
  }, []);

  useEffect(() => {
    if (!open) return undefined;
    const onKey = (event) => {
      if (event.key === 'Escape') setOpen(false);
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [open]);

  const toggle = () => {
    const next = !open;
    setOpen(next);
    if (next) loadItems();
  };

  const openItem = async (item) => {
    if (!item.is_read) {
      await api(`/api/notifications/${item.id}/read/`, { method: 'POST' });
      setItems((current) =>
        current.map((entry) =>
          entry.id === item.id ? { ...entry, is_read: true, read_at: new Date().toISOString() } : entry,
        ),
      );
      setUnread((value) => Math.max(value - 1, 0));
    }
    setOpen(false);
    if (item.report && item.can_open === false) return;
    // Open exactly what the notice points at. An empty target means the report
    // was deleted, so the bell stays put instead of jumping to Account.
    if (item.target) {
      navigate(item.target);
      return;
    }
    if (item.announcement_id) navigate(`/announcements/${item.announcement_id}`);
    else if (item.report) navigate(`/reports/${item.report}`);
  };

  const markAll = async () => {
    await api('/api/notifications/read-all/', { method: 'POST' });
    setItems((current) =>
      current.map((entry) => ({ ...entry, is_read: true, read_at: entry.read_at || new Date().toISOString() })),
    );
    setUnread(0);
  };

  return (
    <div className="bell-wrap" ref={wrapRef}>
      <button
        type="button"
        className="icon-btn bell-trigger"
        onClick={toggle}
        aria-label={`Notifications${unread ? `, ${unread} unread` : ''}`}
        aria-expanded={open}
      >
        <Icon name="bell" size={19} />
        {unread > 0 ? <span className="bell-badge">{unread > 99 ? '99+' : unread}</span> : null}
      </button>

      {open ? (
        <div className="dropdown bell-dropdown">
          <div className="dropdown-head between">
            <strong>Notifications</strong>
            <button
              type="button"
              className="link-btn"
              onClick={markAll}
              disabled={!unread}
              title={unread ? 'Mark every notification as read' : 'No unread notifications'}
            >
              Mark all read
            </button>
          </div>

          {loading ? (
            <div className="dropdown-empty">Loading…</div>
          ) : error ? (
            <div className="dropdown-empty">{error}</div>
          ) : items.length === 0 ? (
            <div className="dropdown-empty">You have no notifications yet.</div>
          ) : (
            <div className="bell-list">
              {items.map((item) => (
                <button
                  type="button"
                  key={item.id}
                  className={`bell-item${item.is_read ? '' : ' unread'}`}
                  onClick={() => openItem(item)}
                >
                  <span className="bell-dot" aria-hidden />
                  <span className="bell-copy">
                    <strong>{item.title}</strong>
                    {item.body ? <span>{item.body}</span> : null}
                    <span className="muted bell-time">{formatDateTime(item.created_at)}</span>
                    {item.report && item.can_open === false ? (
                      <span className="muted bell-time">No longer available to you</span>
                    ) : null}
                  </span>
                </button>
              ))}
            </div>
          )}
        </div>
      ) : null}
    </div>
  );
}
