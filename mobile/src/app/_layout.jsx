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
import { colors } from '../theme/tokens';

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
    if (fontsLoaded || fontError) {
      setBooted(true);
      return undefined;
    }
    const timer = setTimeout(() => setBooted(true), BOOT_TIMEOUT_MS);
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
            contentStyle: { backgroundColor: colors.lav200 },
            // Splash to login, login to home: a cross-fade reads as the brand
            // screen dissolving into the app, where a slide would look like a
            // step backwards. Routes inside a group set their own animation.
            animation: 'fade',
            animationDuration: 260,
          }}
        />
      </AuthGate>
    </AuthProvider>
  );
}
