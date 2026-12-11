/**
 * Boot timing and the first destination.
 *
 * The launch screen is one continuous animation, so every part of the startup
 * has to agree on when it began: fonts, the "welcome already shown" check and
 * the brand delay all finish before the splash is taken down. Two separate
 * splash screens (one in the root layout, one on the `/` route) used to play
 * one after the other, which read as a stutter.
 */

export const APP_STARTED_AT = Date.now();

/** How long the launch screen stays up, at least. One continuous move. */
export const SPLASH_MS = 2600;

/** Where the app goes when the launch screen ends. Set before the router runs. */
let startDestination = '/(auth)/login';

export function setStartDestination(path) {
  startDestination = path || '/(auth)/login';
}

export function getStartDestination() {
  return startDestination;
}
