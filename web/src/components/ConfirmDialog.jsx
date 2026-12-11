import { useEffect, useState } from 'react';

import Icon from './Icon';
import { Modal } from './ui';

/**
 * A confirmation dialog for actions that are hard to undo.
 *
 * The browser's native confirm() is quick but it belongs to the browser, not
 * iCare: it cannot be styled, it cannot include a reason field, and on some
 * installed browsers it can be suppressed entirely. This dialog uses the same
 * modal as the rest of the app and keeps the destructive button visually
 * separate from Cancel.
 */
export default function ConfirmDialog({
  open,
  title,
  message,
  confirmLabel = 'Confirm',
  cancelLabel = 'Cancel',
  tone = 'danger',
  busy = false,
  reasonLabel = '',
  reasonPlaceholder = '',
  onConfirm,
  onCancel,
}) {
  const [reason, setReason] = useState('');

  useEffect(() => {
    if (open) setReason('');
  }, [open]);

  if (!open) return null;

  return (
    <Modal
      title={title}
      onClose={busy ? () => {} : onCancel}
      dismissOnBackdrop={!busy}
    >
      <div className={`confirm-dialog ${tone}`}>
        <div className="confirm-copy">
          <span className="confirm-icon" aria-hidden="true">
            <Icon name={tone === 'danger' ? 'alert' : 'check'} size={20} />
          </span>
          <p>{message}</p>
        </div>

        {reasonLabel ? (
          <label className="field confirm-reason">
            <span>{reasonLabel}</span>
            <textarea
              className="textarea"
              value={reason}
              placeholder={reasonPlaceholder}
              onChange={(event) => setReason(event.target.value)}
              disabled={busy}
            />
          </label>
        ) : null}

        <div className="confirm-actions">
          <button type="button" className="btn ghost" onClick={onCancel} disabled={busy}>
            {cancelLabel}
          </button>
          <button
            type="button"
            className={`btn${tone === 'danger' ? ' danger' : ''}`}
            onClick={() => onConfirm(reason.trim())}
            disabled={busy}
          >
            {busy ? 'Working…' : confirmLabel}
          </button>
        </div>
      </div>
    </Modal>
  );
}
