import { Link, useRouter } from 'expo-router';
import { useEffect, useRef, useState } from 'react';
import {
  Keyboard,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  useWindowDimensions,
  View,
} from 'react-native';

import { BrandMark, ErrorBanner, Field, PrimaryButton, Reveal, ScreenBackground } from '../../components/ui';
import { api } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { colors, fonts, radii, spacing } from '../../theme/tokens';

export default function LoginScreen() {
  const router = useRouter();
  const { signIn } = useAuth();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const passwordRef = useRef(null);
  // Demonstration credentials. The backend only serves this list in demo mode
  // and answers 404 on a real deployment, so a released build can never show
  // accounts that are meant for a presentation.
  const [demo, setDemo] = useState(null);
  // While the keyboard is open the screen shows a compact lockup, so the form
  // and the error message never push the logo up into the dark band where a
  // purple mark on purple artwork disappears.
  const [keyboardOpen, setKeyboardOpen] = useState(false);
  const { height } = useWindowDimensions();

  useEffect(() => {
    const show = Keyboard.addListener('keyboardDidShow', () => setKeyboardOpen(true));
    const hide = Keyboard.addListener('keyboardDidHide', () => setKeyboardOpen(false));
    return () => {
      show.remove();
      hide.remove();
    };
  }, []);

  useEffect(() => {
    let mounted = true;
    (async () => {
      const result = await api('/api/auth/demo-accounts/');
      if (mounted && result.ok && result.data) setDemo(result.data);
    })();
    return () => {
      mounted = false;
    };
  }, []);

  const fillDemo = (account) => {
    setUsername(account.username);
    setPassword(account.password);
    setError('');
  };

  const onSubmit = async () => {
    setError('');
    if (!username.trim() || !password) {
      setError('Enter your Student ID and password.');
      return;
    }
    setBusy(true);
    const result = await signIn(username, password);
    setBusy(false);
    if (result.ok) {
      // Accounts flagged at sign-in (an older password, or an administrator
      // reset) have to choose a new password before reaching the app.
      if (result.user?.must_change_password) {
        router.replace('/(auth)/change-password');
        return;
      }
      router.replace('/(tabs)/home');
    } else {
      setError(result.error);
    }
  };

  return (
    <ScreenBackground>
      <ScrollView
        style={styles.scroll}
        contentContainerStyle={[
          styles.content,
          {
            // Keeps the lockup clear of the dark band. It shrinks while the
            // keyboard is open, where the shortest possible header matters.
            paddingTop: keyboardOpen ? spacing.xl : Math.max(84, Math.round(height * 0.11)),
          },
        ]}
        keyboardShouldPersistTaps="handled"
        keyboardDismissMode="on-drag"
        showsVerticalScrollIndicator={false}
      >
        {/* Staggered entrance: the screen assembles top to bottom instead of
            popping in on one frame, which is what a cold start looked like. */}
        <Reveal offset={18}>
          <View style={[styles.brand, keyboardOpen && styles.brandCompact]}>
            <BrandMark size={keyboardOpen ? 44 : 76} />
            <Text style={[styles.wordmark, keyboardOpen && styles.wordmarkCompact]}>iCare</Text>
            {keyboardOpen ? null : (
              <Text style={styles.tagline}>You Share, I Care</Text>
            )}
          </View>
        </Reveal>

        <Reveal delay={90}>
          <View style={[styles.heading, keyboardOpen && styles.headingCompact]}>
            <Text style={[styles.title, keyboardOpen && styles.titleCompact]}>
              Welcome Back!
            </Text>
            {keyboardOpen ? null : <Text style={styles.subtitle}>Log in to continue.</Text>}
          </View>
        </Reveal>

        <Reveal delay={150}>
          <ErrorBanner message={error} />

          <View style={styles.form}>
            <Field
              icon="person-outline"
              label="Student ID"
              placeholder="Student ID"
              value={username}
              onChangeText={setUsername}
              testID="login-username"
              returnKeyType="next"
              onSubmitEditing={() => passwordRef.current?.focus()}
              compact
            />
            <Field
              ref={passwordRef}
              icon="lock-closed-outline"
              label="Password"
              placeholder="Password"
              value={password}
              onChangeText={setPassword}
              secure={!showPassword}
              onToggleSecure={() => setShowPassword((v) => !v)}
              testID="login-password"
              returnKeyType="done"
              onSubmitEditing={onSubmit}
              compact
            />
          </View>
        </Reveal>

        <Reveal delay={210}>
          <PrimaryButton label="Log In" onPress={onSubmit} loading={busy} />
        </Reveal>

        <Reveal delay={240}>
          <Pressable
            onPress={() => router.push('/(auth)/forgot-password')}
            style={styles.forgot}
            accessibilityRole="button"
          >
            <Text style={styles.forgotText}>Forgot password?</Text>
          </Pressable>
        </Reveal>

        {demo && !keyboardOpen ? (
          <Reveal delay={255}>
            <View style={styles.demoCard}>
              <Text style={styles.demoTitle}>Demo student account</Text>
              <Text style={styles.demoHint}>Tap to fill the form.</Text>

              <Pressable
                onPress={() => fillDemo(demo.student)}
                style={styles.demoRow}
                accessibilityRole="button"
                accessibilityLabel={`Fill the student demo account ${demo.student.username}`}
              >
                <Text style={styles.demoName}>{demo.student.full_name}</Text>
                <Text style={styles.demoCreds}>
                  {demo.student.username} · {demo.student.password}
                </Text>
              </Pressable>

              <Text style={styles.demoNotice}>{demo.notice}</Text>
            </View>
          </Reveal>
        ) : null}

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
  scroll: { flex: 1 },
  content: {
    flexGrow: 1,
    paddingHorizontal: 20,
    paddingBottom: spacing.xxxl,
  },
  brand: { alignItems: 'center', marginBottom: spacing.lg },
  brandCompact: { marginBottom: spacing.sm },
  wordmarkCompact: { fontSize: 30, marginTop: 0 },
  headingCompact: { marginTop: 0, marginBottom: spacing.md },
  titleCompact: { fontSize: 22 },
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
  demoCard: {
    marginTop: spacing.xl,
    padding: spacing.md,
    borderRadius: radii.card,
    backgroundColor: 'rgba(255,255,255,0.5)',
    gap: 4,
  },
  demoTitle: {
    fontSize: 13,
    fontFamily: fonts.semi,
    color: colors.textPrimary,
  },
  demoHint: {
    fontSize: 11,
    fontFamily: fonts.regular,
    color: colors.textMuted,
    marginBottom: 2,
  },
  demoRow: { paddingVertical: 2 },
  demoName: {
    fontSize: 11,
    fontFamily: fonts.medium,
    color: colors.textSecondary,
  },
  demoCreds: {
    fontSize: 11,
    fontFamily: fonts.regular,
    color: colors.brand600,
  },
  demoNotice: {
    marginTop: 8,
    fontSize: 10.5,
    lineHeight: 15,
    fontFamily: fonts.regular,
    color: colors.textSecondary,
  },
  footer: {
    flexDirection: 'row',
    justifyContent: 'center',
    marginTop: spacing.lg,
  },
  forgot: { alignItems: 'center', marginTop: spacing.md },
  forgotText: {
    color: colors.brand700,
    fontFamily: fonts.semi,
    fontSize: 14,
  },
  footerText: { color: colors.textSecondary, fontFamily: fonts.regular, fontSize: 14 },
  footerLink: {
    color: colors.brand700,
    fontFamily: fonts.semi,
    fontSize: 14,
  },
});
