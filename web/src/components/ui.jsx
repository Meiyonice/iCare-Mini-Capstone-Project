import { useEffect } from 'react';

export const STATUS_TONES = {
  submitted: { bg: 'var(--status-submitted-bg)', fg: 'var(--status-submitted-fg)' },
  under_review: { bg: 'var(--status-review-bg)', fg: 'var(--status-review-fg)' },
  in_progress: { bg: 'var(--status-progress-bg)', fg: 'var(--status-progress-fg)' },
  awaiting_info: { bg: 'var(--status-info-bg)', fg: 'var(--status-info-fg)' },
  resolved: { bg: 'var(--status-resolved-bg)', fg: 'var(--status-resolved-fg)' },
  closed: { bg: 'var(--status-closed-bg)', fg: 'var(--status-closed-fg)' },
};

export function StatusPill({ status, label }) {
  const tone = STATUS_TONES[status] || STATUS_TONES.submitted;
  return (
    <span className="pill" style={{ background: tone.bg, color: tone.fg }}>
      {label || status}
    </span>
  );
}

export function TypePill({ type }) {
  const anonymous = type === 'anonymous';
  return (
    <span
      className="pill"
      style={{
        background: anonymous ? 'var(--lav-100)' : '#E7F0FB',
        color: anonymous ? 'var(--brand-700)' : 'var(--status-info-fg)',
      }}
    >
      {anonymous ? 'Anonymous' : 'Confidential'}
    </span>
  );
}

export function ErrorBanner({ message }) {
  if (!message) return null;
  return <div className="error-banner">{message}</div>;
}

export function EmptyState({ children }) {
  return <div className="empty">{children}</div>;
}

export function Modal({ title, children, onClose }) {
  useEffect(() => {
    const onKey = (event) => event.key === 'Escape' && onClose();
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);

  return (
    <div className="modal-backdrop" onClick={onClose} role="presentation">
      <div className="modal" onClick={(event) => event.stopPropagation()} role="dialog">
        <h3>{title}</h3>
        {children}
      </div>
    </div>
  );
}

export function formatDate(value) {
  if (!value) return '—';
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? '—'
    : date.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
}

export function formatDateTime(value) {
  if (!value) return '—';
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? '—'
    : date.toLocaleString('en-US', {
        month: 'short',
        day: 'numeric',
        hour: 'numeric',
        minute: '2-digit',
      });
}
