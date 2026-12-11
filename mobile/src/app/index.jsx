import { Redirect } from 'expo-router';

import { getStartDestination } from '../lib/boot';

/**
 * The route the app opens on.
 *
 * The root layout keeps the launch screen up until the fonts are ready, the
 * welcome flag has been read and the brand move has played; it records where
 * to go in lib/boot.js. This route only forwards that decision, so the splash
 * is drawn once and never restarts on the way to sign-in.
 */
export default function SplashScreen() {
  return <Redirect href={getStartDestination()} />;
}
