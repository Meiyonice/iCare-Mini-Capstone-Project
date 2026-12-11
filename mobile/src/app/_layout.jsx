import {
  Poppins_400Regular,
  Poppins_500Medium,
  Poppins_600SemiBold,
  Poppins_700Bold,
  useFonts,
} from '@expo-google-fonts/poppins';
import { Stack, useRouter, useSegments } from 'expo-router';
import { StatusBar } from 'expo-status-bar';
import { useEffect, useState } from 'react';

import { SplashArt } from '../components/ui';
import { AuthProvider, useAuth } from '../lib/auth';
import { SPLASH_MS, setStartDestination } from '../lib/boot';
import { registerPush } from '../lib/push';
import { hasSeenWelcome } from '../lib/storage';

// Fonts are an asset download on a device. If it stalls or fails, the app must
// still start (Poppins falls back to the system font) rather than stay blank.
const BOOT_TIMEOUT_MS = 2500;

/**
 * The launch screen, held in one place.
 *
 * The splash used to be drawn twice: once here while the fonts loaded, then
 * again on the `/` route for four seconds. The second drawing started its fade
 * and slide from the beginning, and a font that arrived mid-move changed the
 * wordmark under it, so the start looked stuttery and only half played.
 *
 * Now one splash stays mounted until every part of the boot has finished —
 * fonts (or their timeout), the welcome flag, the clear-up of an old stored
 * token, and the brand move itself. The route then forwards to the right
 * screen, so nothing is drawn twice and nothing moves twice.
 */
function BootGate({ fontsReady, ready, children }) {
  const { loading } = useAuth();
  const [brandDone, setBrandDone] = useState(false);

  useEffect(() => {
    const timer = setTimeout(() => setBrandDone(true), SPLASH_MS);
    return () => clearTimeout(timer);
  }, []);

  if (!ready || !brandDone || loading) {
    return <SplashArt fontsReady={fontsReady} />;
  }
  return children;
}

function AuthGate({ children }) {
  const { user, loading } = useAuth();
  const segments = useSegments();
  const router = useRouter();

  // Bind this phone to the account once it is signed in, so an alert can be
  // shown while the app is closed (lib/push.js).
  useEffect(() => {
    if (user) registerPush();
  }, [user]);

  useEffect(() => {
    if (loading) return;
    const top = segments[0];
    // The splash route resolves its own redirect.
    if (top === undefined) return;
    const inAuthFlow = top === '(auth)';
    if (!user && !inAuthFlow) router.replace('/(auth)/login');
  }, [loading, router, segments, user]);

  // The launch screen has already ended by the time this can run.
  if (loading) return null;
  return children;
}

export default function RootLayout() {
  const [fontsLoaded, fontError] = useFonts({
    Poppins_400Regular,
    Poppins_500Medium,
    Poppins_600SemiBold,
    Poppins_700Bold,
  });
  const [fontTimeout, setFontTimeout] = useState(false);
  const [destination, setDestination] = useState(null);

  useEffect(() => {
    // A timer start, not a render-derived value: the app must open even when
    // the font download never finishes.
    const timer = setTimeout(() => setFontTimeout(true), BOOT_TIMEOUT_MS);
    return () => clearTimeout(timer);
  }, []);

  useEffect(() => {
    let active = true;
    hasSeenWelcome().then((seen) => {
      if (!active) return;
      const path = seen ? '/(auth)/login' : '/(auth)/welcome';
      // Written before the router can mount, so the `/` route forwards at once.
      setStartDestination(path);
      setDestination(path);
    });
    return () => {
      active = false;
    };
  }, []);

  // The lockup fades in with the real brand font, so the wordmark never swaps
  // typeface in the middle of its entrance.
  const fontsReady = fontsLoaded || Boolean(fontError) || fontTimeout;
  const booted = fontsReady && destination !== null;

  return (
    <AuthProvider>
      <BootGate fontsReady={fontsReady} ready={booted}>
        <StatusBar style="dark" />
        <AuthGate>
          <Stack
            screenOptions={{
              headerShown: false,
              // The field's foot colour: where the artwork does not reach, the
              // screen still ends in the same tone instead of a lavender block.
              contentStyle: { backgroundColor: '#a177cf' },
              // Routes outside the tab group (detail, form, list-over-tab) slide
              // in from the right. A slide keeps the previous screen visible
              // while the new one arrives, so its elements do not vanish; tab
              // screens and the auth flow keep their own fade/slide.
              animation: 'slide_from_right',
              animationDuration: 260,
            }}
          />
        </AuthGate>
      </BootGate>
    </AuthProvider>
  );
}
