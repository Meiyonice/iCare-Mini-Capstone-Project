import { useEffect, useRef } from 'react';
import { createPortal } from 'react-dom';
import { Link } from 'react-router-dom';

import Icon from './Icon';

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
        background: anonymous ? 'var(--status-submitted-bg)' : 'var(--status-info-bg)',
        color: anonymous ? 'var(--status-submitted-fg)' : 'var(--status-info-fg)',
      }}
    >
      {anonymous ? 'Anonymous' : 'Confidential'}
    </span>
  );
}

export function PriorityPill({ priority, label }) {
  const tones = {
    critical: { bg: 'var(--danger-bg)', fg: 'var(--danger)' },
    high: { bg: 'var(--status-review-bg)', fg: 'var(--status-review-fg)' },
    normal: { bg: 'var(--lav-100)', fg: 'var(--brand-700)' },
    low: { bg: 'var(--status-closed-bg)', fg: 'var(--status-closed-fg)' },
  };
  const tone = tones[priority] || tones.normal;
  return (
    <span className="pill" style={{ background: tone.bg, color: tone.fg }}>
      {label || priority}
    </span>
  );
}

/**
 * One summary card for every dashboard figure.
 *
 * `quiet` is the default so a page does not turn every number into a headline;
 * `attention` is kept for figures that ask for action today. When `to` is set,
 * the whole card is a link to the list filtered to exactly that number, so a
 * metric nobody can inspect is never shown.
 */
export function StatCard({ label, value, hint, tone = 'quiet', to }) {
  const body = (
    <>
      <span className="stat-label">{label}</span>
      <strong className="stat-value">{value}</strong>
      {hint ? <span className="stat-hint">{hint}</span> : null}
    </>
  );
  const className = tone && tone !== 'quiet' ? `stat-card ${tone}` : 'stat-card';
  if (!to) return <div className={className}>{body}</div>;
  return (
    <Link className={className} to={to}>
      {body}
    </Link>
  );
}

export function ErrorBanner({ message }) {
  if (!message) return null;
  // role="alert" makes validation and request failures announced instead of
  // silently appearing above the form.
  return (
    <div className="error-banner" role="alert">
      {message}
    </div>
  );
}

export function EmptyState({ children, compact = false }) {
  return <div className={compact ? 'empty compact' : 'empty'}>{children}</div>;
}

export function Modal({ title, children, onClose, dismissOnBackdrop = true }) {
  const dialogRef = useRef(null);
  const titleId = useRef(`modal-title-${Math.random().toString(36).slice(2, 8)}`);

  // Escape closes the dialog and Tab stays inside it. Without the second part
  // a keyboard user could tab into the page behind the backdrop and lose the
  // dialog entirely.
  useEffect(() => {
    const onKey = (event) => {
      if (event.key === 'Escape') {
        onClose();
        return;
      }
      if (event.key !== 'Tab') return;
      const node = dialogRef.current;
      if (!node) return;
      const focusable = [
        ...node.querySelectorAll(
          'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])',
        ),
      ].filter((element) => element.offsetParent !== null);
      if (focusable.length === 0) return;
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      const active = document.activeElement;
      if (!node.contains(active)) {
        event.preventDefault();
        first.focus();
      } else if (event.shiftKey && active === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && active === last) {
        event.preventDefault();
        first.focus();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);

  // Focus enters the dialog on open and returns to whatever opened it on
  // close, so the trigger is not lost behind the backdrop.
  useEffect(() => {
    const previous = document.activeElement;
    const node = dialogRef.current;
    // The close control is the first focusable element in the dialog, so leave
    // it out when choosing the field the dialog opens on.
    const fields = node
      ? [
          ...node.querySelectorAll(
            'input:not([disabled]), select:not([disabled]), textarea:not([disabled]), button:not([disabled]), a[href]',
          ),
        ].filter((element) => !element.hasAttribute('data-modal-close'))
      : [];
    (fields[0] || node)?.focus();
    return () => {
      if (previous && typeof previous.focus === 'function') previous.focus();
    };
  }, []);

  // Modals are rendered straight into <body>. Dialogs opened from the topbar
  // would otherwise be trapped inside the header's backdrop-filter containing
  // block and get clipped to the top of the screen.
  useEffect(() => {
    const previous = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => {
      document.body.style.overflow = previous;
    };
  }, []);

  return createPortal(
    <div
      className="modal-backdrop"
      onClick={dismissOnBackdrop ? onClose : undefined}
      role="presentation"
    >
      <div
        className="modal"
        onClick={(event) => event.stopPropagation()}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId.current}
        tabIndex={-1}
        ref={dialogRef}
      >
        <div className="modal-head">
          <h3 id={titleId.current}>{title}</h3>
          <button
            type="button"
            className="modal-close"
            onClick={onClose}
            aria-label="Close dialog"
            data-modal-close=""
          >
            <Icon name="close" size={16} />
          </button>
        </div>
        {children}
      </div>
    </div>,
    document.body,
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

/**
 * Date, time and timezone for records where the exact moment matters (last
 * sign-in). The optional zone comes from the school's configured timezone so a
 * reader in another region still sees the school's clock, not their own.
 */
export function formatDateTimeFull(value, timeZone) {
  if (!value) return '-';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return '-';
  return date.toLocaleString('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
    timeZoneName: 'short',
    ...(timeZone ? { timeZone } : {}),
  });
}

/**
 * Compact date and time for a dense table cell, still read on the school's
 * clock rather than the reader's. The full form (with its zone name) belongs
 * in the cell's title attribute.
 */
export function formatDateTimeShort(value, timeZone) {
  if (!value) return '-';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return '-';
  return date.toLocaleString('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
    ...(timeZone ? { timeZone } : {}),
  });
}
