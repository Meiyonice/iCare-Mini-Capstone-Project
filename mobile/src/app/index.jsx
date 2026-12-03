import { Redirect } from 'expo-router';
import { useEffect, useState } from 'react';

import { SplashArt } from '../components/ui';
import { useAuth } from '../lib/auth';

// Long enough to read the brand screen, short enough not to feel like a stall.
const SPLASH_MS = 1200;

/**
 * Launch screen.
 *
 * The hand-off is a declarative <Redirect> rather than router.replace() inside a
 * timer: on Android the imperative call could run before the router had a route
 * to replace, and the timer had nothing to recover with, which left the splash
 * on screen with no way forward. Rendering <Redirect> also means the navigation
 * is retried automatically by the router if it is not ready yet.
 */
export default function SplashScreen() {
  const { user, loading } = useAuth();
  const [elapsed, setElapsed] = useState(false);

  useEffect(() => {
    // Wait for the stored session first: that decides between Home and Login.
    if (loading) return undefined;
    const timer = setTimeout(() => setElapsed(true), SPLASH_MS);
    return () => clearTimeout(timer);
  }, [loading, user]);

  if (elapsed) return <Redirect href={user ? '/(tabs)/home' : '/(auth)/login'} />;
  return <SplashArt />;
}
