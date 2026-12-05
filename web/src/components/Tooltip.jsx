import { useCallback, useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';

const MAX_WIDTH = 420;
const MARGIN = 12;
const GAP = 8;

/**
 * A small tooltip for text that a table column has to clip.
 *
 * The bubble is rendered into <body> with fixed positioning: the log tables
 * scroll inside an overflow container, and a tooltip positioned inside it
 * would be cut off at the table edge. It opens on hover and on keyboard focus,
 * so the full text is reachable without a mouse, and closes on Escape.
 */
export default function Tooltip({ label, children }) {
  const triggerRef = useRef(null);
  const [position, setPosition] = useState(null);

  const compute = useCallback(() => {
    const trigger = triggerRef.current;
    if (!trigger || !label) return null;
    const rect = trigger.getBoundingClientRect();
    // Scrolled out of the table and the window: nothing to point at.
    if (rect.bottom < 8 || rect.top > window.innerHeight - 8) return null;
    const width = Math.min(MAX_WIDTH, window.innerWidth - MARGIN * 2);
    const left = Math.min(
      Math.max(rect.left, MARGIN),
      window.innerWidth - width - MARGIN,
    );
    // Near the bottom of the window the bubble would hang off-screen, so it
    // opens upwards instead.
    const above = window.innerHeight - rect.bottom < 160;
    return {
      left,
      top: above ? rect.top - GAP : rect.bottom + GAP,
      width,
      above,
    };
  }, [label]);

  const hideTimer = useRef(0);
  const hideNow = useCallback(() => {
    clearTimeout(hideTimer.current);
    setPosition(null);
  }, []);
  // Leaving the cell for the bubble must not close it: long details scroll
  // inside the tooltip, so the pointer has to be able to reach it.
  const hideSoon = useCallback(() => {
    clearTimeout(hideTimer.current);
    hideTimer.current = setTimeout(() => setPosition(null), 140);
  }, []);
  const keepOpen = useCallback(() => clearTimeout(hideTimer.current), []);
  const show = useCallback(() => setPosition(compute()), [compute]);
  const open = position !== null;

  useEffect(() => {
    if (!open) return undefined;
    let frame = 0;
    // Focusing a cell scrolls it into view, and the table itself scrolls. Keep
    // the bubble attached to its cell instead of closing on the first scroll.
    const reposition = () => {
      if (frame) return;
      frame = requestAnimationFrame(() => {
        frame = 0;
        setPosition(compute());
      });
    };
    const onKey = (event) => {
      if (event.key === 'Escape') hideNow();
    };
    window.addEventListener('scroll', reposition, true);
    window.addEventListener('resize', reposition);
    window.addEventListener('keydown', onKey);
    return () => {
      if (frame) cancelAnimationFrame(frame);
      clearTimeout(hideTimer.current);
      window.removeEventListener('scroll', reposition, true);
      window.removeEventListener('resize', reposition);
      window.removeEventListener('keydown', onKey);
    };
  }, [open, compute, hideNow]);

  return (
    <>
      <span
        ref={triggerRef}
        className="tooltip-trigger"
        tabIndex={0}
        onMouseEnter={() => {
          keepOpen();
          show();
        }}
        onMouseLeave={hideSoon}
        onFocus={show}
        onBlur={hideNow}
      >
        {children}
      </span>
      {open
        ? createPortal(
            <div
              className="tooltip"
              role="tooltip"
              onMouseEnter={keepOpen}
              onMouseLeave={hideSoon}
              style={{
                left: position.left,
                top: position.top,
                width: position.width,
                transform: position.above ? 'translateY(-100%)' : undefined,
              }}
            >
              {label}
            </div>,
            document.body,
          )
        : null}
    </>
  );
}
