import { useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';

import { downloadAttachment, fetchAttachment } from '../api/download';
import Icon from './Icon';

/**
 * In-app evidence viewer.
 *
 * The file is fetched with the signed-in account's token, so the backend's
 * report permission check still applies: a reader who may not see the report
 * gets the same 404 as a missing file. The blob URL lives only in this tab and
 * is revoked when the viewer closes, so nothing becomes publicly reachable.
 *
 * Images and PDFs open in place; video and audio use the browser's own player;
 * anything else offers the download instead of guessing.
 */
function previewKind(attachment) {
  const name = (attachment.original_name || '').toLowerCase();
  const mime = (attachment.mime_type || '').toLowerCase();
  if (attachment.kind === 'image' || mime.startsWith('image/')) return 'image';
  if (mime === 'application/pdf' || name.endsWith('.pdf')) return 'pdf';
  if (attachment.kind === 'video' || mime.startsWith('video/')) return 'video';
  if (attachment.kind === 'audio' || mime.startsWith('audio/')) return 'audio';
  return 'other';
}

export default function EvidencePreview({ attachment, onClose }) {
  const kind = previewKind(attachment);
  const [state, setState] = useState({ status: 'loading', url: '', error: '' });
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [downloading, setDownloading] = useState(false);
  const drag = useRef(null);

  useEffect(() => {
    if (kind === 'other') {
      setState({ status: 'ready', url: '', error: '' });
      return undefined;
    }
    let url = '';
    let cancelled = false;
    (async () => {
      const result = await fetchAttachment(`${attachment.url}?inline=1`);
      if (cancelled) {
        if (result.url) URL.revokeObjectURL(result.url);
        return;
      }
      if (!result.ok) {
        setState({
          status: 'error',
          url: '',
          error:
            result.status === 404
              ? 'You do not have access to this file, or it is no longer stored.'
              : 'The file could not be loaded. Try the download instead.',
        });
        return;
      }
      url = result.url;
      setState({ status: 'ready', url, error: '' });
    })();
    return () => {
      cancelled = true;
      if (url) URL.revokeObjectURL(url);
    };
  }, [attachment.url, kind]);

  useEffect(() => {
    const onKey = (event) => {
      if (event.key === 'Escape') onClose();
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [onClose]);

  const setZoomLevel = (next) => {
    const value = Math.min(4, Math.max(1, next));
    setZoom(value);
    if (value === 1) setPan({ x: 0, y: 0 });
  };

  const onPointerDown = (event) => {
    if (zoom === 1) return;
    event.currentTarget.setPointerCapture?.(event.pointerId);
    drag.current = { x: event.clientX, y: event.clientY, origin: pan };
  };

  const onPointerMove = (event) => {
    if (!drag.current) return;
    setPan({
      x: drag.current.origin.x + (event.clientX - drag.current.x),
      y: drag.current.origin.y + (event.clientY - drag.current.y),
    });
  };

  const onPointerUp = () => {
    drag.current = null;
  };

  const download = async () => {
    setDownloading(true);
    await downloadAttachment(attachment.url, attachment.original_name);
    setDownloading(false);
  };

  return createPortal(
    <div className="modal-backdrop" onClick={onClose} role="presentation">
      <div
        className="modal evidence-modal"
        onClick={(event) => event.stopPropagation()}
        role="dialog"
        aria-modal="true"
        aria-labelledby="evidence-title"
      >
        <div className="row between evidence-head">
          <div className="evidence-title">
            <h3 id="evidence-title">{attachment.original_name}</h3>
            <span className="muted tiny">
              {attachment.kind}
              {attachment.size_bytes
                ? ` · ${Math.max(1, Math.round(attachment.size_bytes / 1024))} KB`
                : ''}
            </span>
          </div>
          <button type="button" className="icon-btn" onClick={onClose} aria-label="Close preview">
            <Icon name="close" size={16} />
          </button>
        </div>

        <div className="evidence-body">
          {state.status === 'loading' ? (
            <p className="muted tiny">Loading evidence…</p>
          ) : null}

          {state.status === 'error' ? <div className="error-banner">{state.error}</div> : null}

          {state.status === 'ready' && kind === 'image' ? (
            <div
              className={`evidence-image-wrap${zoom > 1 ? ' zoomed' : ''}`}
              onPointerDown={onPointerDown}
              onPointerMove={onPointerMove}
              onPointerUp={onPointerUp}
              onPointerCancel={onPointerUp}
              onDoubleClick={() => setZoomLevel(zoom > 1 ? 1 : 2)}
            >
              <img
                src={state.url}
                alt={attachment.original_name}
                draggable={false}
                style={{ transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom})` }}
              />
            </div>
          ) : null}

          {state.status === 'ready' && kind === 'pdf' ? (
            <iframe className="evidence-frame" src={state.url} title={attachment.original_name} />
          ) : null}

          {state.status === 'ready' && kind === 'video' ? (
            <video className="evidence-media" src={state.url} controls />
          ) : null}

          {state.status === 'ready' && kind === 'audio' ? (
            <audio className="evidence-audio" src={state.url} controls />
          ) : null}

          {state.status === 'ready' && kind === 'other' ? (
            <p className="muted tiny">
              This file type cannot be shown in the browser. Download it to open it on your device.
            </p>
          ) : null}
        </div>

        <div className="row between evidence-actions">
          <div className="row" style={{ gap: 6 }}>
            {kind === 'image' && state.status === 'ready' ? (
              <>
                <button
                  type="button"
                  className="btn ghost small"
                  onClick={() => setZoomLevel(zoom - 0.5)}
                  disabled={zoom <= 1}
                  aria-label="Zoom out"
                >
                  −
                </button>
                <span className="muted tiny evidence-zoom">{Math.round(zoom * 100)}%</span>
                <button
                  type="button"
                  className="btn ghost small"
                  onClick={() => setZoomLevel(zoom + 0.5)}
                  disabled={zoom >= 4}
                  aria-label="Zoom in"
                >
                  +
                </button>
              </>
            ) : null}
            {state.status === 'ready' && state.url && kind !== 'other' ? (
              <button
                type="button"
                className="btn ghost small"
                onClick={() => window.open(state.url, '_blank', 'noopener')}
              >
                Open in new tab
              </button>
            ) : null}
          </div>
          <div className="row" style={{ gap: 8 }}>
            <button type="button" className="btn ghost small" onClick={onClose}>
              Close
            </button>
            <button type="button" className="btn small" onClick={download} disabled={downloading}>
              <Icon name="download" size={14} /> {downloading ? 'Downloading…' : 'Download'}
            </button>
          </div>
        </div>
      </div>
    </div>,
    document.body,
  );
}
