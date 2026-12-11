import { useEffect } from 'react';

/** How often a screen reloads itself while its tab is visible. */
export const LIVE_REFRESH_MS = 20_000;

/**
 * Reload a screen in the background.
 *
 * Staff share one portal. An administrator adds an account, an invited person
 * chooses a password, a report changes office: the other open screens keep the
 * old data until somebody reloads the page. This calls `load` on an interval
 * while the tab is visible, and once again when the tab comes back, so a list
 * is current without a manual refresh.
 *
 * `load` must be stable (wrap it in useCallback) and must not show a loading
 * state, or the table would blink every time it refreshes.
 */
export function useLiveRefresh(load, { enabled = true, intervalMs = LIVE_REFRESH_MS } = {}) {
  useEffect(() => {
    if (!enabled) return undefined;

    let timer = null;
    const stop = () => {
      if (timer) {
        clearInterval(timer);
        timer = null;
      }
    };
    // A hidden tab does nothing: polling in the background only adds load.
    const tick = () => {
      if (typeof document !== 'undefined' && document.visibilityState !== 'visible') return;
      load();
    };
    const start = () => {
      stop();
      timer = setInterval(tick, intervalMs);
    };
    const onVisibility = () => {
      if (document.visibilityState === 'visible') {
        tick();
        start();
      } else {
        stop();
      }
    };

    start();
    document.addEventListener('visibilitychange', onVisibility);
    window.addEventListener('focus', tick);
    return () => {
      stop();
      document.removeEventListener('visibilitychange', onVisibility);
      window.removeEventListener('focus', tick);
    };
  }, [enabled, intervalMs, load]);
}
