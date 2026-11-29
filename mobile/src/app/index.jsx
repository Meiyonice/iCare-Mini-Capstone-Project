import { useRouter } from 'expo-router';
import { StatusBar } from 'expo-status-bar';
import { useEffect } from 'react';
import { Image, StyleSheet, Text, View } from 'react-native';

import splashBg from '../../assets/brand/bg-splash.png';
import logoPale from '../../assets/brand/logo-pale.png';
import { useAuth } from '../lib/auth';
import { colors, fonts, spacing } from '../theme/tokens';

export default function SplashScreen() {
  const router = useRouter();
  const { user, loading } = useAuth();

  useEffect(() => {
    if (loading) return undefined;
    const timer = setTimeout(() => {
      router.replace(user ? '/(tabs)/home' : '/(auth)/login');
    }, 1400);
    return () => clearTimeout(timer);
  }, [loading, user, router]);

  return (
    <View style={styles.bg}>
      <StatusBar style="light" />
      {/* Plain absolute Image: ImageBackground kept the artwork at its natural
          size on web and left bare strips on the right and bottom. */}
      <Image source={splashBg} style={styles.art} resizeMode="cover" />
      <View style={styles.content}>
        <Image source={logoPale} style={styles.logo} resizeMode="contain" />
        <Text style={styles.wordmark}>iCare</Text>
        <Text style={styles.tagline}>You Share, I Care</Text>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  bg: { flex: 1, backgroundColor: colors.brand900 },
  art: { ...StyleSheet.absoluteFillObject, width: '100%', height: '100%' },
  content: { flex: 1, alignItems: 'center', justifyContent: 'center' },
  logo: { width: 132, height: 132, marginBottom: spacing.md },
  wordmark: {
    fontSize: 54,
    fontFamily: fonts.bold,
    color: colors.white,
    letterSpacing: 1,
  },
  tagline: {
    marginTop: spacing.xs,
    fontSize: 17,
    fontStyle: 'italic',
    fontFamily: fonts.regular,
    color: colors.white,
    opacity: 0.92,
  },
});
