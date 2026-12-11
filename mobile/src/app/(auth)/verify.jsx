import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import { useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';

import { BrandMark, ErrorBanner, Field, PrimaryButton, ScreenBackground, TopBar } from '../../components/ui';
import { api, errorMessage } from '../../lib/api';
import { colors, fonts, radii, spacing } from '../../theme/tokens';

export default function VerifyScreen() {
  const router = useRouter();
  const [studentId, setStudentId] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const onSubmit = async () => {
    setError('');
    if (!studentId.trim() || !password) {
      setError('Enter your Student ID and school password.');
      return;
    }
    setBusy(true);
    const result = await api('/api/auth/sis/verify/', {
      method: 'POST',
      body: { student_id: studentId.trim(), sis_password: password },
    });
    setBusy(false);

    if (result.ok) {
      router.push({
        pathname: '/(auth)/create-account',
        params: {
          ticket: result.data.ticket,
          studentId: result.data.student.student_id,
          name: result.data.student.full_name,
        },
      });
      return;
    }
    setError(errorMessage(result.data, 'Verification failed. Please try again.'));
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

        <Text style={styles.title}>Student Verification</Text>
        <Text style={styles.subtitle}>
          Use your school account to confirm you are an{'\n'}enrolled student.
        </Text>

        <ErrorBanner message={error} />

        <View style={styles.form}>
          <Field
            icon="person-outline"
            label="Student ID"
            placeholder="Student ID"
            value={studentId}
            onChangeText={setStudentId}
            testID="verify-student-id"
            compact
          />
          <Field
            icon="lock-closed-outline"
            label="School password"
            placeholder="Password"
            value={password}
            onChangeText={setPassword}
            secure={!showPassword}
            onToggleSecure={() => setShowPassword((v) => !v)}
            testID="verify-password"
            compact
          />
        </View>

        <PrimaryButton label="Verify Student" onPress={onSubmit} loading={busy} />

        <View style={styles.note}>
          <Ionicons name="information-circle-outline" size={18} color={colors.brand700} />
          <Text style={styles.noteText}>
            Only verified students can create an iCare account.
          </Text>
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
    marginBottom: spacing.xl,
    fontSize: 15,
    fontFamily: fonts.regular,
    color: colors.textSecondary,
    textAlign: 'center',
    lineHeight: 22,
  },
  form: { gap: spacing.md, marginBottom: spacing.xl },
  note: {
    flexDirection: 'row',
    gap: spacing.md,
    backgroundColor: 'rgba(255,255,255,0.45)',
    borderRadius: radii.sm,
    padding: spacing.lg,
    marginTop: spacing.lg,
    alignItems: 'center',
  },
  noteText: {
    flex: 1,
    fontSize: 13,
    fontFamily: fonts.regular,
    color: colors.textSecondary,
    lineHeight: 19,
  },
});
