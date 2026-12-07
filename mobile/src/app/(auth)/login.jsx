import { Link, useRouter } from 'expo-router';
import { useEffect, useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';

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
  // Demonstration credentials. The backend only serves this list in demo mode
  // and answers 404 on a real deployment, so a released build can never show
  // accounts that are meant for a presentation.
  const [demo, setDemo] = useState(null);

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
              label="Student ID"
              placeholder="Student ID"
              value={username}
              onChangeText={setUsername}
              testID="login-username"
              compact
            />
            <Field
              icon="lock-closed-outline"
              label="Password"
              placeholder="Password"
              value={password}
              onChangeText={setPassword}
              secure={!showPassword}
              onToggleSecure={() => setShowPassword((v) => !v)}
              testID="login-password"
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

        {demo ? (
          <Reveal delay={255}>
            <View style={styles.demoCard}>
              <Text style={styles.demoTitle}>Demo accounts</Text>
              <Text style={styles.demoHint}>Tap one to fill the form.</Text>

              <Text style={styles.demoGroup}>STUDENT</Text>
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

              <Text style={styles.demoGroup}>ADMINISTRATOR</Text>
              <Pressable
                onPress={() => fillDemo(demo.admin)}
                style={styles.demoRow}
                accessibilityRole="button"
                accessibilityLabel={`Fill the administrator demo account ${demo.admin.username}`}
              >
                <Text style={styles.demoName}>{demo.admin.role_label}</Text>
                <Text style={styles.demoCreds}>
                  {demo.admin.username} · {demo.admin.password}
                </Text>
              </Pressable>

              <Text style={styles.demoGroup}>DEPARTMENT PERSONNEL</Text>
              {demo.departments.map((group) => (
                <View key={group.code} style={styles.demoOffice}>
                  <Text style={styles.demoOfficeName}>{group.label}</Text>
                  {group.accounts.map((account) => (
                    <Pressable
                      key={account.username}
                      onPress={() => fillDemo(account)}
                      style={styles.demoRow}
                      accessibilityRole="button"
                      accessibilityLabel={`Fill the ${group.label} demo account ${account.username}`}
                    >
                      <Text style={styles.demoName}>{account.position}</Text>
                      <Text style={styles.demoCreds}>
                        {account.username} · {account.password}
                      </Text>
                    </Pressable>
                  ))}
                </View>
              ))}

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
  demoGroup: {
    marginTop: 6,
    fontSize: 9.5,
    letterSpacing: 0.8,
    fontFamily: fonts.semi,
    color: colors.textMuted,
  },
  demoOffice: { gap: 2 },
  demoOfficeName: {
    fontSize: 11,
    fontFamily: fonts.medium,
    color: colors.textSecondary,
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
    textDecorationLine: 'underline',
  },
  footerText: { color: colors.textSecondary, fontFamily: fonts.regular, fontSize: 14 },
  footerLink: {
    color: colors.brand700,
    fontFamily: fonts.semi,
    fontSize: 14,
    textDecorationLine: 'underline',
  },
});
