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

// Fonts are an asset download on a device. If it stalls or fails, the app must
// still start (Poppins falls back to the system font) rather than stay blank.
const BOOT_TIMEOUT_MS = 2500;

/**
 * Keeps the branded splash on screen until the stored session has been read,
 * then keeps signed-out users out of protected screens.
 *
 * The gate used to return null, which on a device shows nothing but the window
 * colour from app.json — an empty purple screen with no way forward. It now
 * renders the splash artwork instead, so a slow session read looks like the app
 * starting up.
 *
 * Without the gate itself, a deep link or a page reload (a new screen mounted
 * straight away) fired its API calls before the token was restored and every
 * request came back 401.
 */
function AuthGate({ children }) {
  const { user, loading } = useAuth();
  const segments = useSegments();
  const router = useRouter();

  useEffect(() => {
    if (loading) return;
    const top = segments[0];
    // The splash route resolves its own redirect.
    if (top === undefined) return;
    const inAuthFlow = top === '(auth)';
    if (!user && !inAuthFlow) router.replace('/(auth)/login');
  }, [loading, router, segments, user]);

  if (loading) return <SplashArt />;
  return children;
}

export default function RootLayout() {
  const [fontsLoaded, fontError] = useFonts({
    Poppins_400Regular,
    Poppins_500Medium,
    Poppins_600SemiBold,
    Poppins_700Bold,
  });
  const [booted, setBooted] = useState(false);

  useEffect(() => {
    // A timer start, not a render-derived value: the app must open even when
    // the font download never finishes.
    const timer = setTimeout(() => setBooted(true), BOOT_TIMEOUT_MS);
    if (fontsLoaded || fontError) {
      clearTimeout(timer);
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setBooted(true);
    }
    return () => clearTimeout(timer);
  }, [fontsLoaded, fontError]);

  if (!booted) return <SplashArt />;

  return (
    <AuthProvider>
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
    </AuthProvider>
  );
}
