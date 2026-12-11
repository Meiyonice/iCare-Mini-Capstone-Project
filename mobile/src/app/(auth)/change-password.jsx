import { useRouter } from 'expo-router';
import { useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';

import { AppDialog } from '../../components/dialog';
import PasswordChecklist from '../../components/PasswordChecklist';
import {
  BrandMark,
  ErrorBanner,
  Field,
  PrimaryButton,
  ScreenBackground,
  TopBar,
} from '../../components/ui';
import { api, errorMessage } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { isStrongPassword } from '../../lib/passwordPolicy';
import { colors, fonts, spacing } from '../../theme/tokens';

/**
 * Changing the password of the account that is already signed in.
 *
 * The current password is the proof of ownership here, which is why this screen
 * asks nothing about the Student ID or the school password. Those belong to the
 * signed-out reset (Forgot password), where the SIS record is the only thing
 * that can vouch for the student.
 */
export default function ChangePasswordScreen() {
  const router = useRouter();
  const { signOut } = useAuth();
  const [current, setCurrent] = useState('');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [showCurrent, setShowCurrent] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirm, setShowConfirm] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [changed, setChanged] = useState(false);

  const onSubmit = async () => {
    setError('');
    if (!current) {
      setError('Enter your current password.');
      return;
    }
    if (password !== confirm) {
      setError('The two new passwords do not match.');
      return;
    }
    if (!isStrongPassword(password)) {
      setError('Choose a new password that meets every requirement listed under the field.');
      return;
    }
    setBusy(true);
    const result = await api('/api/auth/change-password/', {
      method: 'POST',
      body: {
        current_password: current,
        new_password: password,
        new_password_confirm: confirm,
      },
    });
    setBusy(false);
    if (!result.ok) {
      setError(errorMessage(result.data, 'Could not change the password.'));
      return;
    }
    // The password behind this session just changed, so the app asks for the
    // new one instead of carrying on with a session the student no longer
    // thinks of as protected.
    await signOut();
    setChanged(true);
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

        <Text style={styles.title}>Change your password</Text>
        <Text style={styles.subtitle}>
          Enter your current password, then choose the new one.
        </Text>

        <ErrorBanner message={error} />

        <View style={styles.form}>
          <Field
            icon="lock-closed-outline"
            label="Current password"
            placeholder="Current password"
            value={current}
            onChangeText={setCurrent}
            secure={!showCurrent}
            onToggleSecure={() => setShowCurrent((v) => !v)}
            testID="change-current-password"
            compact
          />
          <Field
            icon="lock-closed-outline"
            label="New password"
            placeholder="New password"
            value={password}
            onChangeText={setPassword}
            secure={!showPassword}
            onToggleSecure={() => setShowPassword((v) => !v)}
            testID="change-new-password"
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
            testID="change-confirm-password"
            compact
          />
        </View>

        <PrimaryButton label="Change Password" onPress={onSubmit} loading={busy} />

        <Text style={styles.note}>
          Your new password must be at least 12 characters and cannot be your Student ID. You
          will sign in again on this phone afterwards.
        </Text>
      </ScrollView>

      <AppDialog
        visible={changed}
        icon="checkmark-circle"
        title="Password changed"
        message="Sign in again with your new password."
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
