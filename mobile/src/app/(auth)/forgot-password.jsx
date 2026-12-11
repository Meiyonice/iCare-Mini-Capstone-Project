import { useRouter } from 'expo-router';
import { useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';

import { AppDialog } from '../../components/dialog';
import {
  BrandMark,
  ErrorBanner,
  Field,
  PrimaryButton,
  ScreenBackground,
  TopBar,
} from '../../components/ui';
import PasswordChecklist from '../../components/PasswordChecklist';
import { api, errorMessage } from '../../lib/api';
import { isStrongPassword } from '../../lib/passwordPolicy';
import { colors, fonts, radii, spacing } from '../../theme/tokens';

/**
 * Forgotten password for students.
 *
 * iCare cannot send mail, so the school password (the same credential used at
 * registration) is what proves the account belongs to the person asking. Step 1
 * verifies it and returns a short-lived single-use ticket; step 2 redeems that
 * ticket for a new iCare password.
 */
export default function ForgotPasswordScreen() {
  const router = useRouter();

  const [step, setStep] = useState(1);
  const [studentId, setStudentId] = useState('');
  const [schoolPassword, setSchoolPassword] = useState('');
  const [showSchoolPassword, setShowSchoolPassword] = useState(false);
  const [ticket, setTicket] = useState('');
  const [accountId, setAccountId] = useState('');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirm, setShowConfirm] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [resetDone, setResetDone] = useState(false);

  const verify = async () => {
    setError('');
    if (!studentId.trim() || !schoolPassword) {
      setError('Enter your Student ID and school password.');
      return;
    }
    setBusy(true);
    const result = await api('/api/auth/password/reset/', {
      method: 'POST',
      body: { student_id: studentId.trim(), sis_password: schoolPassword },
    });
    setBusy(false);
    if (!result.ok) {
      setError(errorMessage(result.data, 'Verification failed. Please try again.'));
      return;
    }
    setTicket(result.data.ticket);
    setAccountId(result.data.account_id);
    setSchoolPassword('');
    setStep(2);
  };

  const reset = async () => {
    setError('');
    if (password !== confirm) {
      setError('The two passwords do not match.');
      return;
    }
    if (!isStrongPassword(password)) {
      setError('Choose a password that meets every requirement listed under the field.');
      return;
    }
    setBusy(true);
    const result = await api('/api/auth/password/reset/confirm/', {
      method: 'POST',
      body: { ticket, new_password: password, new_password_confirm: confirm },
    });
    setBusy(false);
    if (!result.ok) {
      setError(errorMessage(result.data, 'Could not reset the password. Please try again.'));
      return;
    }
    // The ticket is spent now, so the dialog moves the student to sign in.
    setResetDone(true);
  };

  return (
    <ScreenBackground>
      <TopBar title="" onBack={() => (step === 1 ? router.back() : setStep(1))} />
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

        <Text style={styles.title}>
          {step === 1 ? 'Forgot your password?' : 'Set a new password'}
        </Text>
        <Text style={styles.subtitle}>
          {step === 1
            ? 'Verify your Student ID with your school password. We will then let you choose a new iCare password.'
            : 'Choose a new iCare password that meets every requirement listed below.'}
        </Text>

        {step === 2 && accountId ? (
          <View style={styles.accountCard}>
            <Text style={styles.accountCardLabel}>Your Account ID</Text>
            <Text style={styles.accountCardValue}>{accountId}</Text>
          </View>
        ) : null}

        <ErrorBanner message={error} />

        <View style={styles.form}>
          {step === 1 ? (
            <>
              <Field
                icon="person-outline"
                label="Student ID"
                placeholder="Student ID"
                value={studentId}
                onChangeText={setStudentId}
                testID="reset-student-id"
                compact
              />
              <Field
                icon="lock-closed-outline"
                label="School password"
                placeholder="Password"
                value={schoolPassword}
                onChangeText={setSchoolPassword}
                secure={!showSchoolPassword}
                onToggleSecure={() => setShowSchoolPassword((v) => !v)}
                testID="reset-school-password"
                compact
              />
            </>
          ) : (
            <>
              <Field
                icon="lock-closed-outline"
                label="New password"
                placeholder="New password"
                value={password}
                onChangeText={setPassword}
                secure={!showPassword}
                onToggleSecure={() => setShowPassword((v) => !v)}
                testID="reset-new-password"
                compact
              />
              <PasswordChecklist value={password} />
              <Field
                icon="lock-closed-outline"
                label="Confirm new password"
                placeholder="Confirm password"
                value={confirm}
                onChangeText={setConfirm}
                secure={!showConfirm}
                onToggleSecure={() => setShowConfirm((v) => !v)}
                testID="reset-confirm-password"
                compact
              />
            </>
          )}
        </View>

        <PrimaryButton
          label={step === 1 ? 'Verify Student' : 'Reset Password'}
          onPress={step === 1 ? verify : reset}
          loading={busy}
        />

        <Text style={styles.note}>
          {step === 1
            ? 'Only a currently enrolled student with an active iCare account can reset here.'
            : 'This signs you out everywhere else. If you did not ask for this, contact an iCare administrator.'}
        </Text>
      </ScrollView>

      <AppDialog
        visible={resetDone}
        icon="checkmark-circle"
        title="Password reset"
        message={`Sign in with your Account ID ${accountId} and your new password.`}
        confirmLabel="Sign in"
        onConfirm={() => router.replace('/(auth)/login')}
        onCancel={() => router.replace('/(auth)/login')}
      />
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
    marginBottom: spacing.lg,
    fontSize: 15,
    fontFamily: fonts.regular,
    color: colors.textSecondary,
    textAlign: 'center',
    lineHeight: 22,
  },
  accountCard: {
    marginBottom: spacing.md,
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
  form: { gap: spacing.md, marginBottom: spacing.xl },
  note: {
    marginTop: spacing.lg,
    fontSize: 12,
    fontFamily: fonts.regular,
    color: colors.textMuted,
    textAlign: 'center',
    lineHeight: 18,
  },
});
