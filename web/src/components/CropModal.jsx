import { useCallback, useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';

import {
  MAX_ZOOM,
  MIN_ZOOM,
  clampOffset,
  clampZoom,
  coverScale,
  cropRect,
  panLimit,
} from '../lib/cropGeometry';

const STAGE_FALLBACK = 320;
const OUTPUT = 512;
const PREVIEW = 64;
const MAX_BYTES = 8 * 1024 * 1024;
const NUDGE = 12;

/**
 * Square crop editor for the profile picture.
 *
 * The mechanics follow the previous PELEC304 project: the photo is scaled to
 * cover a square stage, the user pans it and zooms it, and exactly the visible
 * square is drawn onto a 512px canvas. Two things are different here, because
 * this editor sits in a responsive app:
 *
 * * the stage is measured, so its maths follow its real size on a phone. The old
 *   fixed 320px stage saved a slightly different crop on a narrow screen;
 * * the small round preview shows the same scale and offset, so what the user
 *   approves is what the avatar shows.
 */
export default function CropModal({ file, onCancel, onComplete, busy = false }) {
  const imgRef = useRef(null);
  const stageRef = useRef(null);
  const drag = useRef(null);
  const pinch = useRef(null);
  const pointers = useRef(new Map());

  const [src, setSrc] = useState('');
  const [natural, setNatural] = useState(null);
  const [stage, setStage] = useState(STAGE_FALLBACK);
  const [zoom, setZoomState] = useState(1);
  const [offset, setOffsetState] = useState({ x: 0, y: 0 });
  const [error, setError] = useState('');

  const setZoom = useCallback(
    (next) => {
      const value = clampZoom(next);
      setZoomState(value);
      setOffsetState((current) =>
        natural ? clampOffset(current, stage, natural, value) : current,
      );
    },
    [natural, stage],
  );

  const setOffset = useCallback(
    (next) => {
      setOffsetState(natural ? clampOffset(next, stage, natural, zoom) : next);
    },
    [natural, stage, zoom],
  );

  const reset = useCallback(() => {
    setZoomState(1);
    setOffsetState({ x: 0, y: 0 });
  }, []);

  useEffect(() => {
    if (!file) return undefined;
    setError('');
    if (!file.type?.startsWith('image/')) {
      setError('Choose a JPG, PNG, WebP or other image file.');
      return undefined;
    }
    if (file.size > MAX_BYTES) {
      setError('That image is larger than 8 MB. Choose a smaller file.');
      return undefined;
    }
    const url = URL.createObjectURL(file);
    setSrc(url);
    setNatural(null);
    reset();
    return () => URL.revokeObjectURL(url);
  }, [file, reset]);

  // The stage is sized by CSS; measure it so the crop maths uses its real width
  // (a phone shows a smaller stage than a laptop).
  useEffect(() => {
    const node = stageRef.current;
    if (!node || typeof ResizeObserver === 'undefined') return undefined;
    const observer = new ResizeObserver((entries) => {
      const width = entries[0]?.contentRect?.width;
      if (width) setStage(Math.round(width));
    });
    observer.observe(node);
    return () => observer.disconnect();
  }, [src]);

  useEffect(() => {
    const node = stageRef.current;
    if (!node) return undefined;
    const onWheel = (event) => {
      event.preventDefault();
      setZoom(zoom + -event.deltaY * 0.0018);
    };
    node.addEventListener('wheel', onWheel, { passive: false });
    return () => node.removeEventListener('wheel', onWheel);
  }, [zoom, setZoom]);

  useEffect(() => {
    const onKey = (event) => {
      if (event.key === 'Escape' && !busy) onCancel();
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [busy, onCancel]);

  if (!file) return null;

  const scale = natural ? coverScale(stage, natural) * zoom : 1;
  const displayW = natural ? natural.w * scale : stage;
  const displayH = natural ? natural.h * scale : stage;
  const limit = natural ? panLimit(stage, natural, zoom) : { x: 0, y: 0 };
  const previewScale = PREVIEW / stage;

  const distance = (a, b) => Math.hypot(a.x - b.x, a.y - b.y) || 1;

  const onPointerDown = (event) => {
    if (!natural) return;
    event.currentTarget.setPointerCapture?.(event.pointerId);
    pointers.current.set(event.pointerId, { x: event.clientX, y: event.clientY });
    if (pointers.current.size === 1) {
      drag.current = { x: event.clientX, y: event.clientY, origin: offset };
      pinch.current = null;
    } else if (pointers.current.size === 2) {
      const [a, b] = [...pointers.current.values()];
      drag.current = null;
      pinch.current = { distance: distance(a, b), zoom };
    }
  };

  const onPointerMove = (event) => {
    if (!natural) return;
    if (pointers.current.has(event.pointerId)) {
      pointers.current.set(event.pointerId, { x: event.clientX, y: event.clientY });
    }
    if (pinch.current && pointers.current.size === 2) {
      const [a, b] = [...pointers.current.values()];
      setZoom(pinch.current.zoom * (distance(a, b) / pinch.current.distance));
      return;
    }
    if (!drag.current) return;
    setOffset({
      x: drag.current.origin.x + (event.clientX - drag.current.x),
      y: drag.current.origin.y + (event.clientY - drag.current.y),
    });
  };

  const onPointerUp = (event) => {
    pointers.current.delete(event.pointerId);
    if (pointers.current.size < 2) pinch.current = null;
    if (pointers.current.size === 0) {
      drag.current = null;
    } else if (pointers.current.size === 1) {
      // One finger lifted mid-pinch: carry on dragging from where it is now.
      const [remaining] = [...pointers.current.values()];
      drag.current = { x: remaining.x, y: remaining.y, origin: offset };
    }
  };

  const onKeyDown = (event) => {
    if (!natural) return;
    const moves = {
      ArrowLeft: { x: -NUDGE, y: 0 },
      ArrowRight: { x: NUDGE, y: 0 },
      ArrowUp: { x: 0, y: -NUDGE },
      ArrowDown: { x: 0, y: NUDGE },
    };
    if (moves[event.key]) {
      event.preventDefault();
      setOffset({ x: offset.x + moves[event.key].x, y: offset.y + moves[event.key].y });
      return;
    }
    if (event.key === '+' || event.key === '=') {
      event.preventDefault();
      setZoom(zoom + 0.1);
    } else if (event.key === '-' || event.key === '_') {
      event.preventDefault();
      setZoom(zoom - 0.1);
    }
  };

  const save = () => {
    setError('');
    const image = imgRef.current;
    if (!image || !natural) return;
    const { sx, sy, size } = cropRect({ stage, natural, zoom, offset });

    const canvas = document.createElement('canvas');
    canvas.width = OUTPUT;
    canvas.height = OUTPUT;
    const context = canvas.getContext('2d');
    context.imageSmoothingQuality = 'high';
    context.drawImage(image, sx, sy, size, size, 0, 0, OUTPUT, OUTPUT);
    canvas.toBlob(
      (blob) => {
        if (!blob) {
          setError('Could not prepare the image. Try another file.');
          return;
        }
        onComplete(new File([blob], 'avatar.jpg', { type: 'image/jpeg' }));
      },
      'image/jpeg',
      0.92,
    );
  };

  const imageStyle = {
    width: displayW,
    height: displayH,
    left: `calc(50% + ${offset.x}px)`,
    top: `calc(50% + ${offset.y}px)`,
  };

  return createPortal(
    <div className="modal-backdrop" onClick={busy ? undefined : onCancel} role="presentation">
      <div
        className="modal crop-modal"
        onClick={(event) => event.stopPropagation()}
        role="dialog"
        aria-modal="true"
        aria-labelledby="crop-title"
      >
        <h3 id="crop-title">Profile picture</h3>
        <p className="muted crop-hint">
          Drag the photo to reposition it. Scroll, pinch or use the slider to zoom. The round
          preview matches your saved avatar.
        </p>

        <div
          className="crop-stage"
          ref={stageRef}
          tabIndex={0}
          role="application"
          aria-label="Crop area. Drag to move the photo, arrow keys to nudge it, plus and minus to zoom."
          onPointerDown={onPointerDown}
          onPointerMove={onPointerMove}
          onPointerUp={onPointerUp}
          onPointerCancel={onPointerUp}
          onKeyDown={onKeyDown}
          onDoubleClick={reset}
        >
          {src ? (
            <img
              ref={imgRef}
              src={src}
              alt=""
              draggable={false}
              onLoad={(event) =>
                setNatural({
                  w: event.target.naturalWidth,
                  h: event.target.naturalHeight,
                })
              }
              onError={() => setError('That file could not be read as an image.')}
              style={imageStyle}
            />
          ) : null}
        </div>

        <div className="crop-controls">
          <div className="crop-preview" aria-hidden>
            {src ? (
              <img
                src={src}
                alt=""
                draggable={false}
                style={{
                  width: displayW * previewScale,
                  height: displayH * previewScale,
                  left: `calc(50% + ${offset.x * previewScale}px)`,
                  top: `calc(50% + ${offset.y * previewScale}px)`,
                }}
              />
            ) : null}
          </div>

          <button
            type="button"
            className="btn ghost small crop-step"
            onClick={() => setZoom(zoom - 0.1)}
            disabled={zoom <= MIN_ZOOM}
            aria-label="Zoom out"
          >
            −
          </button>
          <input
            type="range"
            min={MIN_ZOOM}
            max={MAX_ZOOM}
            step="0.01"
            value={zoom}
            onChange={(event) => setZoom(Number(event.target.value))}
            aria-label="Zoom"
          />
          <button
            type="button"
            className="btn ghost small crop-step"
            onClick={() => setZoom(zoom + 0.1)}
            disabled={zoom >= MAX_ZOOM}
            aria-label="Zoom in"
          >
            +
          </button>
          <span className="muted tiny crop-zoom">{Math.round(zoom * 100)}%</span>
        </div>

        <div className="row between crop-links">
          <button
            type="button"
            className="link-btn"
            onClick={reset}
            disabled={busy || (!offset.x && !offset.y && zoom === 1)}
          >
            Reset position
          </button>
          <span className="muted tiny">
            {natural ? `${natural.w} × ${natural.h} px` : ''}
          </span>
        </div>

        {limit.x === 0 && limit.y === 0 && natural ? (
          <p className="muted tiny crop-hint">Zoom in a little to have room to move the photo.</p>
        ) : null}

        {error ? <div className="error-banner">{error}</div> : null}

        <div className="row crop-actions">
          <button type="button" className="btn ghost" onClick={onCancel} disabled={busy}>
            Cancel
          </button>
          <button type="button" className="btn" onClick={save} disabled={busy || !natural}>
            {busy ? 'Saving…' : 'Save picture'}
          </button>
        </div>
      </div>
    </div>,
    document.body,
  );
}
