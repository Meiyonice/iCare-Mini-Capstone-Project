import {
  Poppins_400Regular,
  Poppins_500Medium,
  Poppins_600SemiBold,
  Poppins_700Bold,
  useFonts,
} from '@expo-google-fonts/poppins';
import { Stack, useRouter, useSegments } from 'expo-router';
import { StatusBar } from 'expo-status-bar';
import { useEffect } from 'react';

import { AuthProvider, useAuth } from '../lib/auth';
import { colors } from '../theme/tokens';

/**
 * Keeps the app blank until the stored session has been read, then keeps
 * signed-out users out of protected screens.
 *
 * Without the first part, a deep link or a page reload (a new screen mounted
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

  if (loading) return null;
  return children;
}

export default function RootLayout() {
  const [fontsLoaded] = useFonts({
    Poppins_400Regular,
    Poppins_500Medium,
    Poppins_600SemiBold,
    Poppins_700Bold,
  });

  if (!fontsLoaded) return null;

  return (
    <AuthProvider>
      <StatusBar style="dark" />
      <AuthGate>
        <Stack
          screenOptions={{
            headerShown: false,
            contentStyle: { backgroundColor: colors.lav200 },
            animation: 'slide_from_right',
          }}
        />
      </AuthGate>
    </AuthProvider>
  );
}
