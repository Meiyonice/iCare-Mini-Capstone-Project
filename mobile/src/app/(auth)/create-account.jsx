import { Link, useLocalSearchParams, useRouter } from 'expo-router';
import { useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';

import { BrandMark, ErrorBanner, Field, PrimaryButton, ScreenBackground, TopBar } from '../../components/ui';
import { useAuth } from '../../lib/auth';
import { colors, fonts, spacing } from '../../theme/tokens';

export default function CreateAccountScreen() {
  const router = useRouter();
  const { signUp } = useAuth();
  const { ticket, studentId, name } = useLocalSearchParams();

  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const onSubmit = async () => {
    setError('');
    if (password !== confirm) {
      setError('The two passwords do not match.');
      return;
    }
    if (password.length < 8) {
      setError('Use at least 8 characters for your password.');
      return;
    }
    setBusy(true);
    const result = await signUp({
      ticket,
      username: username.trim(),
      password,
      password_confirm: confirm,
    });
    setBusy(false);
    if (result.ok) {
      router.replace('/(tabs)/home');
    } else {
      setError(result.error);
    }
  };

  return (
    <ScreenBackground>
      <TopBar title="" onBack={() => router.back()} />
      <ScrollView
        contentContainerStyle={styles.content}
        keyboardShouldPersistTaps="handled"
        showsVerticalScrollIndicator={false}
      >
        <View style={styles.brand}>
          <BrandMark size={72} />
        </View>

        <Text style={styles.title}>Create Your Account</Text>
        <Text style={styles.subtitle}>
          You&apos;re all set! Now create your{'\n'}iCare account.
        </Text>
        {studentId ? (
          <Text style={styles.badge}>
            Verified: {name} · {studentId}
          </Text>
        ) : null}

        <ErrorBanner message={error} />

        <View style={styles.form}>
          <Field
            icon="person-outline"
            placeholder="Choose an Account ID"
            value={username}
            onChangeText={setUsername}
            testID="register-username"
          />
          <Field
            icon="lock-closed-outline"
            placeholder="New Password"
            value={password}
            onChangeText={setPassword}
            secure={!showPassword}
            onToggleSecure={() => setShowPassword((v) => !v)}
            testID="register-password"
          />
          <Field
            icon="lock-closed-outline"
            placeholder="Confirm Password"
            value={confirm}
            onChangeText={setConfirm}
            secure={!showPassword}
            onToggleSecure={() => setShowPassword((v) => !v)}
            testID="register-confirm"
          />
        </View>

        <PrimaryButton label="Create Account" onPress={onSubmit} loading={busy} />

        <View style={styles.footer}>
          <Link href="/(auth)/login" style={styles.footerLink}>
            Back to Login
          </Link>
        </View>
      </ScrollView>
    </ScreenBackground>
  );
}

const styles = StyleSheet.create({
  content: { paddingHorizontal: 20, paddingBottom: spacing.xxxl },
  brand: { alignItems: 'center', marginBottom: spacing.md },
  title: {
    fontSize: 26,
    fontFamily: fonts.bold,
    color: colors.textPrimary,
    textAlign: 'center',
  },
  subtitle: {
    marginTop: spacing.sm,
    fontSize: 15,
    fontFamily: fonts.regular,
    color: colors.textSecondary,
    textAlign: 'center',
    lineHeight: 22,
  },
  badge: {
    marginTop: spacing.sm,
    marginBottom: spacing.md,
    textAlign: 'center',
    fontSize: 12,
    fontFamily: fonts.medium,
    color: colors.brand700,
  },
  form: { gap: spacing.md, marginTop: spacing.lg, marginBottom: spacing.xl },
  footer: { alignItems: 'center', marginTop: spacing.lg },
  footerLink: {
    color: colors.textPrimary,
    fontFamily: fonts.semi,
    fontSize: 14,
    textDecorationLine: 'underline',
  },
});
