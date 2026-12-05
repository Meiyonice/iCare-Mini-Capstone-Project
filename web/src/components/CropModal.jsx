import { useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';

import Icon from './Icon';

const STAGE = 320;
const OUTPUT = 512;

export default function CropModal({ file, onCancel, onComplete, busy = false }) {
  const imgRef = useRef(null);
  const drag = useRef(null);
  const [src, setSrc] = useState('');
  const [natural, setNatural] = useState(null);
  const [zoom, setZoom] = useState(1);
  const [offset, setOffset] = useState({ x: 0, y: 0 });
  const [error, setError] = useState('');

  useEffect(() => {
    if (!file) return undefined;
    const url = URL.createObjectURL(file);
    setSrc(url);
    setZoom(1);
    setOffset({ x: 0, y: 0 });
    return () => URL.revokeObjectURL(url);
  }, [file]);

  if (!file) return null;

  const baseScale = natural ? Math.max(STAGE / natural.w, STAGE / natural.h) : 1;
  const scale = baseScale * zoom;
  const displayW = natural ? natural.w * scale : STAGE;
  const displayH = natural ? natural.h * scale : STAGE;

  // Clamp against the zoom level being applied, not the one currently on
  // screen. Passing the next zoom avoids the stale-bounds jump where a
  // picture could slide outside the crop ring while zooming in.
  const clampAt = (next, nextZoom = zoom) => {
    if (!natural) return { x: 0, y: 0 };
    const nextScale = baseScale * nextZoom;
    const nextMaxX = Math.max(0, (natural.w * nextScale - STAGE) / 2);
    const nextMaxY = Math.max(0, (natural.h * nextScale - STAGE) / 2);
    return {
      x: Math.min(nextMaxX, Math.max(-nextMaxX, next.x)),
      y: Math.min(nextMaxY, Math.max(-nextMaxY, next.y)),
    };
  };

  const clamp = (next) => clampAt(next, zoom);

  const onPointerDown = (event) => {
    event.currentTarget.setPointerCapture(event.pointerId);
    drag.current = { x: event.clientX, y: event.clientY, origin: offset };
  };

  const onPointerMove = (event) => {
    if (!drag.current) return;
    setOffset(
      clamp({
        x: drag.current.origin.x + (event.clientX - drag.current.x),
        y: drag.current.origin.y + (event.clientY - drag.current.y),
      }),
    );
  };

  const onPointerUp = () => {
    drag.current = null;
  };

  const save = () => {
    setError('');
    const image = imgRef.current;
    if (!image || !natural) return;
    const cropSize = STAGE / scale;
    const sx = Math.min(
      Math.max(0, natural.w / 2 - offset.x / scale - cropSize / 2),
      natural.w - cropSize,
    );
    const sy = Math.min(
      Math.max(0, natural.h / 2 - offset.y / scale - cropSize / 2),
      natural.h - cropSize,
    );

    const canvas = document.createElement('canvas');
    canvas.width = OUTPUT;
    canvas.height = OUTPUT;
    const context = canvas.getContext('2d');
    context.drawImage(image, sx, sy, cropSize, cropSize, 0, 0, OUTPUT, OUTPUT);
    canvas.toBlob(
      (blob) => {
        if (!blob) {
          setError('Could not prepare the image. Try another file.');
          return;
        }
        const cropped = new File([blob], 'avatar.jpg', { type: 'image/jpeg' });
        onComplete(cropped);
      },
      'image/jpeg',
      0.9,
    );
  };

  return createPortal(
    <div className="modal-backdrop" onClick={onCancel} role="presentation">
      <div className="modal crop-modal" onClick={(event) => event.stopPropagation()} role="dialog">
        <h3>Profile picture</h3>
        <p className="muted" style={{ fontSize: 12, marginBottom: 14 }}>
          Drag to reposition, then zoom until the face sits inside the circle.
        </p>

        <div
          className="crop-stage"
          onPointerDown={onPointerDown}
          onPointerMove={onPointerMove}
          onPointerUp={onPointerUp}
          onPointerCancel={onPointerUp}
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
              style={{
                width: displayW,
                height: displayH,
                left: `calc(50% + ${offset.x}px)`,
                top: `calc(50% + ${offset.y}px)`,
              }}
            />
          ) : null}
          <span className="crop-ring" aria-hidden />
        </div>

        <div className="crop-controls">
          <Icon name="camera" size={16} />
          <input
            type="range"
            min="1"
            max="3"
            step="0.01"
            value={zoom}
            onChange={(event) => {
              const next = Number(event.target.value);
              // Scale the pan with the zoom so the point under the crop ring
              // stays put; otherwise zooming slides the framed face away.
              setOffset((current) => {
                const ratio = next / zoom;
                return clampAt(
                  { x: current.x * ratio, y: current.y * ratio },
                  next,
                );
              });
              setZoom(next);
            }}
            aria-label="Zoom"
          />
          <button
            type="button"
            className="btn ghost small"
            onClick={() => {
              setZoom(1);
              setOffset({ x: 0, y: 0 });
            }}
          >
            Reset
          </button>
        </div>

        {error ? <div className="error-banner">{error}</div> : null}

        <div className="row" style={{ justifyContent: 'flex-end', marginTop: 16 }}>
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
