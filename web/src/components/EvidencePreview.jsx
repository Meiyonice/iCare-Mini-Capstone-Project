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
  // `dragging` disables the CSS transition so the picture follows the pointer
  // exactly; `animateZoom` turns it back on only for button/double-click zooms.
  // A live transition while dragging is what left stale tiles and frames behind.
  const [dragging, setDragging] = useState(false);
  const [animateZoom, setAnimateZoom] = useState(false);
  const drag = useRef(null);
  const wrapRef = useRef(null);
  const imgRef = useRef(null);
  const zoomTimer = useRef(null);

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

  useEffect(() => () => {
    if (zoomTimer.current) clearTimeout(zoomTimer.current);
  }, []);

  // Clamp the pan so the image cannot be dragged off into empty space, which
  // also keeps the compositor from painting large transparent regions.
  const clampPan = (next, level = zoom) => {
    const wrap = wrapRef.current;
    const image = imgRef.current;
    if (!wrap || !image) return next;
    const maxX = Math.max(0, (image.offsetWidth * level - wrap.clientWidth) / 2);
    const maxY = Math.max(0, (image.offsetHeight * level - wrap.clientHeight) / 2);
    return {
      x: Math.min(maxX, Math.max(-maxX, next.x)),
      y: Math.min(maxY, Math.max(-maxY, next.y)),
    };
  };

  const setZoomLevel = (next) => {
    const value = Math.min(4, Math.max(1, next));
    setZoom(value);
    setPan((current) => (value === 1 ? { x: 0, y: 0 } : clampPan(current, value)));
    // Animate only an explicit zoom, never a drag.
    setAnimateZoom(true);
    if (zoomTimer.current) clearTimeout(zoomTimer.current);
    zoomTimer.current = setTimeout(() => setAnimateZoom(false), 160);
  };

  const onPointerDown = (event) => {
    if (zoom === 1) return;
    event.currentTarget.setPointerCapture?.(event.pointerId);
    drag.current = { x: event.clientX, y: event.clientY, origin: pan };
    setAnimateZoom(false);
    setDragging(true);
  };

  const onPointerMove = (event) => {
    if (!drag.current) return;
    setPan(
      clampPan({
        x: drag.current.origin.x + (event.clientX - drag.current.x),
        y: drag.current.origin.y + (event.clientY - drag.current.y),
      }),
    );
  };

  const onPointerUp = () => {
    drag.current = null;
    setDragging(false);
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
              ref={wrapRef}
              className={`evidence-image-wrap${zoom > 1 ? ' zoomed' : ''}${
                dragging ? ' dragging' : ''
              }${animateZoom ? ' animate-zoom' : ''}`}
              onPointerDown={onPointerDown}
              onPointerMove={onPointerMove}
              onPointerUp={onPointerUp}
              onPointerCancel={onPointerUp}
              onDoubleClick={() => setZoomLevel(zoom > 1 ? 1 : 2)}
            >
              <img
                ref={imgRef}
                src={state.url}
                alt={attachment.original_name}
                draggable={false}
                style={{
                  transform: `translate3d(${pan.x}px, ${pan.y}px, 0) scale(${zoom})`,
                }}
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
