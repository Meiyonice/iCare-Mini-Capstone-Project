import { Link, useLocalSearchParams, useRouter } from 'expo-router';
import { useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';

import { Ionicons } from '@expo/vector-icons';

import PasswordChecklist from '../../components/PasswordChecklist';
import { BrandMark, ErrorBanner, Field, PrimaryButton, ScreenBackground, TopBar } from '../../components/ui';
import { useAuth } from '../../lib/auth';
import { isStrongPassword, missingRules } from '../../lib/passwordPolicy';
import { colors, fonts, radii, spacing } from '../../theme/tokens';

// Short names for the checklist rule ids, used in the inline error message.
const RULE_HINT = {
  length: '12 characters or more',
  upper: 'an uppercase letter',
  lower: 'a lowercase letter',
  digit: 'a number',
  symbol: 'a symbol',
};

export default function CreateAccountScreen() {
  const router = useRouter();
  const { signUp } = useAuth();
  const { ticket, studentId, name } = useLocalSearchParams();

  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirm, setShowConfirm] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const onSubmit = async () => {
    setError('');
    if (password !== confirm) {
      setError('The two passwords do not match.');
      return;
    }
    // The backend validates with Django's configured validators; this is the
    // same rule set shown in the checklist, so the form never sends a password
    // the server is going to reject.
    if (!isStrongPassword(password)) {
      const missing = missingRules(password);
      setError(
        missing.length === 1
          ? `Your password still needs: ${missing.map((id) => RULE_HINT[id]).join('')}.`
          : 'Choose a password that meets every requirement listed under the field.',
      );
      return;
    }
    setBusy(true);
    const result = await signUp({
      ticket,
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
        style={styles.scroll}
        contentContainerStyle={styles.content}
        keyboardShouldPersistTaps="handled"
        keyboardDismissMode="on-drag"
        showsVerticalScrollIndicator={false}
      >
        <View style={styles.brand}>
          <BrandMark size={72} />
        </View>

        <Text style={styles.title}>Create Your Account</Text>
        <Text style={styles.subtitle}>
          You&apos;re verified{name ? `, ${name}` : ''}. Set a password for your{'\n'}iCare account.
        </Text>
        {studentId ? (
          <View style={styles.accountCard}>
            <Text style={styles.accountCardLabel}>Your Account ID</Text>
            <Text style={styles.accountCardValue}>{studentId}</Text>
            <Text style={styles.accountCardHint}>
              This is your Student ID. Use it with your password to sign in.
            </Text>
          </View>
        ) : null}

        {/* Said once, where the account is made: the session does not survive
            a closed app, so the password is the only way back in. */}
        <View style={styles.notice}>
          <Ionicons name="information-circle-outline" size={18} color={colors.brand700} />
          <Text style={styles.noticeText}>
            iCare signs you out when you close the app. Keep your Student ID and password to
            sign in again. The password is never saved on the phone.
          </Text>
        </View>

        <ErrorBanner message={error} />

        <View style={styles.form}>
          <Field
            icon="lock-closed-outline"
            label="New password"
            placeholder="New password"
            value={password}
            onChangeText={setPassword}
            secure={!showPassword}
            onToggleSecure={() => setShowPassword((v) => !v)}
            testID="register-password"
            compact
          />
          <PasswordChecklist value={password} />
          <Field
            icon="lock-closed-outline"
            label="Confirm password"
            placeholder="Confirm password"
            value={confirm}
            onChangeText={setConfirm}
            secure={!showConfirm}
            onToggleSecure={() => setShowConfirm((v) => !v)}
            testID="register-confirm"
            compact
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
  scroll: { flex: 1 },
  content: { flexGrow: 1, paddingHorizontal: 20, paddingBottom: spacing.xxxl },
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
  accountCard: {
    marginTop: spacing.md,
    marginBottom: spacing.sm,
    paddingVertical: spacing.md,
    paddingHorizontal: spacing.lg,
    borderRadius: radii.sm,
    backgroundColor: 'rgba(255,255,255,0.55)',
    alignItems: 'center',
  },
  accountCardLabel: {
    fontSize: 11,
    fontFamily: fonts.medium,
    color: colors.textSecondary,
    letterSpacing: 0.6,
    textTransform: 'uppercase',
  },
  accountCardValue: {
    marginTop: 2,
    fontSize: 20,
    fontFamily: fonts.bold,
    color: colors.brand700,
  },
  accountCardHint: {
    marginTop: 4,
    fontSize: 12,
    fontFamily: fonts.regular,
    color: colors.textSecondary,
    textAlign: 'center',
  },
  notice: {
    flexDirection: 'row',
    gap: spacing.sm,
    marginTop: spacing.lg,
    padding: spacing.md,
    borderRadius: radii.sm,
    backgroundColor: 'rgba(255,255,255,0.55)',
  },
  noticeText: {
    flex: 1,
    fontSize: 12,
    lineHeight: 18,
    fontFamily: fonts.regular,
    color: colors.textSecondary,
  },
  form: { gap: spacing.md, marginTop: spacing.lg, marginBottom: spacing.xl },
  footer: { alignItems: 'center', marginTop: spacing.lg },
  footerLink: {
    color: colors.textPrimary,
    fontFamily: fonts.semi,
    fontSize: 14,
  },
});
