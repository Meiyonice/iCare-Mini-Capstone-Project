import { Redirect } from 'expo-router';
import { useEffect, useState } from 'react';

import { SplashArt } from '../components/ui';
import { useAuth } from '../lib/auth';
import { hasSeenWelcome } from '../lib/storage';

// The brand screen is part of the experience: it plays its opening move
// (waves drifting in, the campus drawing fading up) before the app hands off,
// so the first screen is not a flash the student cannot see.
const SPLASH_MS = 4000;

/**
 * Launch screen.
 *
 * No session is restored on launch — tokens are memory-only, so closing the app
 * signs the student out — which leaves one question: where a signed-out person
 * starts. A fresh install gets the one-time welcome screen, every launch after
 * that goes straight to sign-in.
 *
 * The hand-off is a declarative <Redirect> rather than router.replace() inside a
 * timer: on Android the imperative call could run before the router had a route
 * to replace, and the timer had nothing to recover with, which left the splash
 * on screen with no way forward. Rendering <Redirect> also means the navigation
 * is retried automatically by the router if it is not ready yet.
 */
export default function SplashScreen() {
  const { loading } = useAuth();
  const [elapsed, setElapsed] = useState(false);
  const [destination, setDestination] = useState(null);

  useEffect(() => {
    if (loading) return undefined;
    let active = true;
    hasSeenWelcome().then((seen) => {
      if (active) setDestination(seen ? '/(auth)/login' : '/(auth)/welcome');
    });
    const timer = setTimeout(() => setElapsed(true), SPLASH_MS);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [loading]);

  if (elapsed && destination) return <Redirect href={destination} />;
  return <SplashArt />;
}
