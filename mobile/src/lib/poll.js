import { useEffect } from 'react';
import { AppState } from 'react-native';

/** How often a screen on show reloads itself. */
export const LIVE_REFRESH_MS = 10_000;

/**
 * Keep a screen current without a pull-to-refresh.
 *
 * A staff reply, a new school notice or a status change lands in the database
 * while the student is looking at the app; until now the list only changed when
 * the screen was opened again or pulled down. This reloads the screen on an
 * interval, and once when the phone comes back to the app.
 *
 * The timer is tied to the screen being mounted, not to the screen being
 * focused. The focus-based version stopped refreshing on a real phone: the
 * list stayed old until the student switched tabs. A tab screen stays mounted
 * while the app is signed in, so this timer runs for as long as the screen can
 * be seen.
 *
 * `load` must be stable (useCallback) and must not show a loading spinner, or
 * the list would flash every time it refreshes.
 */
export function useLiveRefresh(load, intervalMs = LIVE_REFRESH_MS) {
  useEffect(() => {
    const timer = setInterval(load, intervalMs);
    // Coming back to the app should not wait for the next tick.
    const subscription = AppState.addEventListener('change', (state) => {
      if (state === 'active') load();
    });
    return () => {
      clearInterval(timer);
      subscription.remove();
    };
  }, [intervalMs, load]);
}
