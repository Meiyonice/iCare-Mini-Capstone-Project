import { Link, useRouter } from 'expo-router';
import { useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';

import { BrandMark, ErrorBanner, Field, PrimaryButton, Reveal, ScreenBackground } from '../../components/ui';
import { useAuth } from '../../lib/auth';
import { colors, fonts, spacing } from '../../theme/tokens';

export default function LoginScreen() {
  const router = useRouter();
  const { signIn } = useAuth();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const onSubmit = async () => {
    setError('');
    if (!username.trim() || !password) {
      setError('Enter your iCare Account ID and password.');
      return;
    }
    setBusy(true);
    const result = await signIn(username, password);
    setBusy(false);
    if (result.ok) {
      router.replace('/(tabs)/home');
    } else {
      setError(result.error);
    }
  };

  return (
    <ScreenBackground>
      <ScrollView
        contentContainerStyle={styles.content}
        keyboardShouldPersistTaps="handled"
        showsVerticalScrollIndicator={false}
      >
        {/* Staggered entrance: the screen assembles top to bottom instead of
            popping in on one frame, which is what a cold start looked like. */}
        <Reveal offset={18}>
          <View style={styles.brand}>
            <BrandMark size={76} />
            <Text style={styles.wordmark}>iCare</Text>
            <Text style={styles.tagline}>You Share, I Care</Text>
          </View>
        </Reveal>

        <Reveal delay={90}>
          <View style={styles.heading}>
            <Text style={styles.title}>Welcome Back!</Text>
            <Text style={styles.subtitle}>Log in to continue.</Text>
          </View>
        </Reveal>

        <Reveal delay={150}>
          <ErrorBanner message={error} />

          <View style={styles.form}>
            <Field
              icon="person-outline"
              placeholder="Account ID"
              value={username}
              onChangeText={setUsername}
              testID="login-username"
            />
            <Field
              icon="lock-closed-outline"
              placeholder="Password"
              value={password}
              onChangeText={setPassword}
              secure={!showPassword}
              onToggleSecure={() => setShowPassword((v) => !v)}
              testID="login-password"
            />
          </View>
        </Reveal>

        <Reveal delay={210}>
          <PrimaryButton label="Log In" onPress={onSubmit} loading={busy} />
        </Reveal>

        <Reveal delay={270}>
          <View style={styles.footer}>
            <Text style={styles.footerText}>Don&apos;t have an account? </Text>
            <Link href="/(auth)/verify" style={styles.footerLink}>
              Register
            </Link>
          </View>
        </Reveal>

      </ScrollView>
    </ScreenBackground>
  );
}

const styles = StyleSheet.create({
  content: {
    flexGrow: 1,
    paddingHorizontal: 20,
    // Clears the deep top band of the artwork, as in the reference screen.
    paddingTop: 84,
    paddingBottom: spacing.xxxl,
  },
  brand: { alignItems: 'center', marginBottom: spacing.lg },
  wordmark: {
    fontSize: 52,
    fontFamily: fonts.bold,
    color: colors.brand600,
    marginTop: spacing.sm,
  },
  tagline: {
    fontSize: 16,
    fontStyle: 'italic',
    fontFamily: fonts.regular,
    color: colors.textSecondary,
    opacity: 0.85,
  },
  heading: { alignItems: 'center', marginTop: spacing.md, marginBottom: spacing.xl },
  title: { fontSize: 27, fontFamily: fonts.bold, color: colors.textPrimary },
  subtitle: {
    marginTop: 4,
    fontSize: 15,
    fontFamily: fonts.regular,
    color: colors.textSecondary,
  },
  form: { gap: spacing.md, marginBottom: spacing.xl },
  footer: {
    flexDirection: 'row',
    justifyContent: 'center',
    marginTop: spacing.lg,
  },
  footerText: { color: colors.textSecondary, fontFamily: fonts.regular, fontSize: 14 },
  footerLink: {
    color: colors.brand700,
    fontFamily: fonts.semi,
    fontSize: 14,
    textDecorationLine: 'underline',
  },
});
