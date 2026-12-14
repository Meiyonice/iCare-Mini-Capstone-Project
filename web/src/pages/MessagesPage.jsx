import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';

import { api, errorMessage } from '../api/client';
import Icon from '../components/Icon';
import { useLiveRefresh } from '../lib/useLiveRefresh';
import { useReportSocket } from '../lib/useReportSocket';
import {
  EmptyState,
  ErrorBanner,
  StatusPill,
  TypePill,
  formatDateTime,
} from '../components/ui';

const STATES = [
  ['active', 'Active'],
  ['closed', 'Closed'],
  ['all', 'All'],
];

function senderLabel(message) {
  if (message.is_internal) return 'Internal note';
  if (message.sender_role === 'student') return message.sender_name || 'Student';
  return message.sender_name || 'Staff';
}

export default function MessagesPage() {
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const selectedId = searchParams.get('report') || '';

  // Opening a link straight to a closed thread must not leave the list on
  // Active and make the selected conversation look missing.
  const [state, setState] = useState(() => (searchParams.get('report') ? 'all' : 'active'));
  const [searchInput, setSearchInput] = useState('');
  const [search, setSearch] = useState('');
  const [page, setPage] = useState(1);
  const [data, setData] = useState(null);
  const [listLoading, setListLoading] = useState(true);
  const [conversation, setConversation] = useState(null);
  const [messages, setMessages] = useState([]);
  const [threadLoading, setThreadLoading] = useState(false);
  const [body, setBody] = useState('');
  const [internal, setInternal] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [refreshKey, setRefreshKey] = useState(0);
  const threadRef = useRef(null);

  useEffect(() => {
    const timer = setTimeout(() => {
      setSearch((current) => (current === searchInput ? current : searchInput));
      setPage(1);
    }, 350);
    return () => clearTimeout(timer);
  }, [searchInput]);

  useEffect(() => {
    let active = true;
    setListLoading(true);
    (async () => {
      const params = new URLSearchParams({ state, page: String(page) });
      if (search) params.set('search', search);
      const result = await api(`/api/reports/staff/conversations/?${params.toString()}`);
      if (!active) return;
      if (result.ok) {
        setData(result.data);
        setError('');
      } else {
        setError(errorMessage(result.data, 'Could not load conversations.'));
        setData((current) => current || { count: 0, results: [] });
      }
      setListLoading(false);
    })();
    return () => {
      active = false;
    };
  }, [state, search, page, refreshKey]);

  // The selected conversation lives in the URL, so a link from a report and a
  // browser refresh both reopen the same thread.
  useEffect(() => {
    if (!selectedId) {
      setConversation(null);
      setMessages([]);
      return undefined;
    }
    let active = true;
    setThreadLoading(true);
    setBody('');
    setInternal(false);
    (async () => {
      const [summary, thread] = await Promise.all([
        api(`/api/reports/staff/conversations/${selectedId}/`),
        api(`/api/reports/staff/${selectedId}/messages/`),
      ]);
      if (!active) return;
      if (summary.ok) {
        setConversation(summary.data);
        setError('');
      } else {
        setConversation(null);
        setError(errorMessage(summary.data, 'Could not open this conversation.'));
      }
      setMessages(thread.ok ? thread.data : []);
      setThreadLoading(false);
      // Reading the thread is what marks the student messages as read.
      setData((current) =>
        current
          ? {
              ...current,
              results: current.results.map((row) =>
                String(row.id) === selectedId ? { ...row, unread_count: 0 } : row,
              ),
            }
          : current,
      );
    })();
    return () => {
      active = false;
    };
  }, [selectedId]);

  useEffect(() => {
    const node = threadRef.current;
    if (node) node.scrollTop = node.scrollHeight;
  }, [messages, selectedId]);

  // A student reply or a status change reaches an open Messages screen without
  // a manual reload. The list is re-fetched through `refreshKey`; the open
  // thread is refreshed separately so an in-progress reply is not wiped.
  const liveRefresh = useCallback(() => {
    setRefreshKey((value) => value + 1);
  }, []);
  useLiveRefresh(liveRefresh);

  // The socket is the fast path: it only says that this thread changed, and the
  // same refresh does the actual REST reads (including read markers and the
  // internal-note filter). The interval above remains the fallback.
  const onSocketEvent = useCallback((event) => {
    if (event.event === 'message' || event.event === 'status') {
      setRefreshKey((value) => value + 1);
    }
  }, []);
  useReportSocket(selectedId, onSocketEvent, { enabled: Boolean(selectedId) });

  useEffect(() => {
    if (!selectedId || refreshKey === 0) return undefined;
    let active = true;
    (async () => {
      const [summary, thread] = await Promise.all([
        api(`/api/reports/staff/conversations/${selectedId}/`),
        api(`/api/reports/staff/${selectedId}/messages/`),
      ]);
      if (!active) return;
      // The summary carries status/can_reply, so a closed report disables the
      // composer immediately instead of after the next manual reload.
      if (summary.ok) setConversation(summary.data);
      if (thread.ok) setMessages(thread.data);
    })();
    return () => {
      active = false;
    };
  }, [refreshKey, selectedId]);

  const pages = useMemo(() => Math.max(Math.ceil((data?.count || 0) / 20), 1), [data?.count]);
  const activeFilters = (searchInput.trim() ? 1 : 0) + (state !== 'active' ? 1 : 0);

  const resetFilters = () => {
    setSearchInput('');
    setSearch('');
    setState('active');
    setPage(1);
  };

  const openConversation = (id) => {
    setNotice('');
    setError('');
    setSearchParams({ report: String(id) }, { replace: true });
  };

  const send = async () => {
    if (busy) return;
    if (!body.trim() || !conversation) return;
    setBusy(true);
    setError('');
    const result = await api(`/api/reports/staff/${conversation.id}/messages/`, {
      method: 'POST',
      body: { body: body.trim(), is_internal: internal },
    });
    setBusy(false);
    if (!result.ok) {
      setError(errorMessage(result.data, 'Could not send the message.'));
      return;
    }
    setMessages((current) => [...current, result.data]);
    setConversation((current) =>
      current
        ? {
            ...current,
            message_count: current.message_count + 1,
            last_message: {
              body: result.data.body,
              created_at: result.data.created_at,
              sender_role: 'staff',
              sender_name: result.data.sender_name,
              is_internal: result.data.is_internal,
            },
          }
        : current,
    );
    setNotice(
      result.data.is_internal ? 'Internal note saved.' : 'Reply sent to the student.',
    );
    setBody('');
    setInternal(false);
    // The list is ordered by the newest message, so re-fetch it.
    setRefreshKey((value) => value + 1);
  };

  const rows = data?.results || [];

  return (
    <>
      <div className="filter-bar">
        <div className="search-box">
          <Icon name="search" size={16} />
          <input
            className="input"
            placeholder="Search reference, title or category…"
            value={searchInput}
            onChange={(event) => setSearchInput(event.target.value)}
          />
        </div>
        <select
          className="select"
          aria-label="Conversation state"
          value={state}
          onChange={(event) => {
            setState(event.target.value);
            setPage(1);
          }}
        >
          {STATES.map(([value, label]) => (
            <option key={value} value={value}>
              {label} conversations
            </option>
          ))}
        </select>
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
      </div>

      <ErrorBanner message={error} />
      {notice ? <div className="success-banner">{notice}</div> : null}

      <div className={`messages-layout${selectedId ? ' has-thread' : ''}`}>
        <section className="card messages-list">
          <div className="row between" style={{ marginBottom: 10 }}>
            <h2 style={{ margin: 0 }}>Conversations</h2>
            <span className="muted tiny">
              {data ? `${data.count} ${data.count === 1 ? 'thread' : 'threads'}` : ''}
            </span>
          </div>

          {data === null && listLoading ? (
            <EmptyState>Loading conversations…</EmptyState>
          ) : rows.length === 0 ? (
            <EmptyState>
              {state === 'closed'
                ? 'No closed conversations. A conversation closes when its report is resolved or closed.'
                : state === 'active'
                  ? 'No active conversations match this view.'
                  : 'No conversations match this view.'}
            </EmptyState>
          ) : (
            <>
              <div className="conversation-list">
                {rows.map((row) => (
                  <button
                    key={row.id}
                    type="button"
                    className="conversation-item"
                    aria-current={String(row.id) === selectedId ? 'true' : 'false'}
                    onClick={() => openConversation(row.id)}
                  >
                    <span className="conversation-line">
                      <span className="mono" style={{ fontSize: 11.5 }}>
                        {row.reference}
                      </span>
                      {row.unread_count ? (
                        <span className="unread-badge" aria-label={`${row.unread_count} unread`}>
                          {row.unread_count}
                        </span>
                      ) : row.is_closed ? (
                        <span className="closed-tag">Closed</span>
                      ) : null}
                    </span>
                    <span className="conversation-title">{row.title}</span>
                    <span className="conversation-meta">
                      {row.reporter?.label || 'Student'} · {row.department_name}
                    </span>
                    {row.last_message ? (
                      <span className="conversation-preview">
                        {row.last_message.is_internal
                          ? 'Internal note: '
                          : row.last_message.sender_role === 'student'
                            ? 'Student: '
                            : 'You: '}
                        {row.last_message.body}
                      </span>
                    ) : (
                      <span className="conversation-preview">No messages yet.</span>
                    )}
                    {row.last_message ? (
                      <span className="conversation-meta">
                        {formatDateTime(row.last_message.created_at)}
                      </span>
                    ) : null}
                  </button>
                ))}
              </div>

              <div className="pagination">
                <span>
                  page {page} of {pages}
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
        </section>

        <section className="card messages-thread">
          {selectedId ? (
            <button
              type="button"
              className="btn ghost small messages-back"
              onClick={() => setSearchParams({}, { replace: true })}
            >
              ← All conversations
            </button>
          ) : null}
          {!selectedId ? (
            <EmptyState>Select a conversation to read the thread and reply.</EmptyState>
          ) : threadLoading && !conversation ? (
            <EmptyState>Loading conversation…</EmptyState>
          ) : !conversation ? (
            <EmptyState>That conversation is not available to you.</EmptyState>
          ) : (
            <>
              <div className="conversation-head">
                <div style={{ minWidth: 0 }}>
                  <div className="row" style={{ gap: 8, flexWrap: 'wrap' }}>
                    <span className="mono" style={{ fontSize: 13 }}>
                      {conversation.reference}
                    </span>
                    <TypePill type={conversation.report_type} />
                    <StatusPill
                      status={conversation.status}
                      label={conversation.status_label}
                    />
                    {conversation.is_closed ? (
                      <span className="closed-tag">Conversation closed</span>
                    ) : null}
                  </div>
                  <h2 style={{ marginTop: 8, marginBottom: 2 }}>{conversation.title}</h2>
                  <p className="muted tiny">
                    {conversation.reporter?.label || 'Student'} ·{' '}
                    {(conversation.category_names || []).join(', ')} ·{' '}
                    {conversation.department_name}
                  </p>
                </div>
                <button
                  type="button"
                  className="btn ghost small"
                  onClick={() => navigate(`/reports/${conversation.id}`)}
                >
                  Open report
                </button>
              </div>

              <div className="thread tall" ref={threadRef}>
                {messages.length === 0 ? (
                  <EmptyState>
                    No messages yet. Send the first reply to start the conversation.
                  </EmptyState>
                ) : (
                  messages.map((message) => (
                    <div
                      key={message.id}
                      className={`bubble ${
                        message.is_internal
                          ? 'internal'
                          : message.sender_role === 'student'
                            ? 'student'
                            : 'staff'
                      }`}
                    >
                      <div style={{ fontSize: 11, opacity: 0.8 }}>{senderLabel(message)}</div>
                      {message.body}
                      <div className="meta">{formatDateTime(message.created_at)}</div>
                    </div>
                  ))
                )}
              </div>

              {conversation.can_reply ? (
                <>
                  <div className="field" style={{ marginTop: 12 }}>
                    <textarea
                      className="textarea"
                      rows={3}
                      placeholder={
                        internal
                          ? 'Internal note (never shown to the student)'
                          : 'Reply to the student'
                      }
                      value={body}
                      onChange={(event) => setBody(event.target.value)}
                      onKeyDown={(event) => {
                        // Enter adds a line; Ctrl/⌘+Enter sends, the shortcut
                        // people expect in a message box.
                        if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) {
                          event.preventDefault();
                          send();
                        }
                      }}
                    />
                  </div>
                  <div className="row between" style={{ marginTop: 10 }}>
                    <label className="row" style={{ fontSize: 12, cursor: 'pointer' }}>
                      <input
                        type="checkbox"
                        checked={internal}
                        onChange={(event) => setInternal(event.target.checked)}
                      />
                      Internal note
                    </label>
                    <button
                      className="btn"
                      type="button"
                      onClick={send}
                      disabled={busy || !body.trim()}
                      title={
                        busy
                          ? 'Sending…'
                          : !body.trim()
                            ? 'Write a message first.'
                            : internal
                              ? 'Save this internal note'
                              : 'Send this reply to the student'
                      }
                    >
                      {internal ? 'Save note' : 'Send reply'}
                    </button>
                  </div>
                </>
              ) : (
                <div className="info-note" style={{ marginTop: 12 }}>
                  <Icon name="lock" size={16} />
                  <span style={{ flex: 1 }}>
                    {conversation.is_closed
                      ? 'This conversation is closed because the report is resolved. Its messages are kept as history; reopen the report to continue it.'
                      : `Only personnel of the responsible office (${conversation.department_name}) or a coordinating office that accepted can reply.`}
                  </span>
                </div>
              )}
            </>
          )}
        </section>
      </div>
    </>
  );
}
