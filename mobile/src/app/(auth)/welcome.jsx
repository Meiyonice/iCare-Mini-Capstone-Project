import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import { useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';

import { BrandMark, PrimaryButton, Reveal, ScreenBackground } from '../../components/ui';
import { markWelcomeSeen } from '../../lib/storage';
import { colors, fonts, radii, spacing } from '../../theme/tokens';

/**
 * First-run welcome, shown once per install (see `app/index.jsx`).
 *
 * This is not the returning-user sign-in screen: it introduces what iCare is
 * for and what happens to a report, then hands over to sign-in, which is where
 * the account form and Register live.
 */
const POINTS = [
  {
    icon: 'shield-checkmark-outline',
    title: 'Anonymous or confidential',
    body: 'You decide when you submit whether your name is included.',
  },
  {
    icon: 'lock-closed-outline',
    title: 'Read by the right office',
    body: 'Your report goes to the office that handles that kind of concern, and to nobody else.',
  },
  {
    icon: 'document-text-outline',
    title: 'Follow it to the end',
    body: 'Track the status and reply to the office in My Reports.',
  },
];

export default function WelcomeScreen() {
  const router = useRouter();
  const [busy, setBusy] = useState(false);

  const onStart = async () => {
    setBusy(true);
    // Remembered so this introduction is not shown again on this device. It
    // carries no personal data — see lib/storage.js.
    await markWelcomeSeen();
    router.replace('/(auth)/login');
  };

  return (
    <ScreenBackground>
      <ScrollView
        contentContainerStyle={styles.content}
        showsVerticalScrollIndicator={false}
      >
        <Reveal offset={18}>
          <View style={styles.brand}>
            <BrandMark size={84} />
            <Text style={styles.wordmark}>iCare</Text>
            <Text style={styles.tagline}>You Share, I Care</Text>
          </View>
        </Reveal>

        <Reveal delay={90}>
          <View style={styles.heading}>
            <Text style={styles.title}>Welcome to iCare</Text>
            <Text style={styles.subtitle}>
              A private way to tell your school about a concern, and to hear back from
              the staff who handle it.
            </Text>
          </View>
        </Reveal>

        <Reveal delay={150}>
          <View style={styles.points}>
            {POINTS.map((point) => (
              <View key={point.title} style={styles.point}>
                <View style={styles.pointIcon}>
                  <Ionicons name={point.icon} size={20} color={colors.brand700} />
                </View>
                <View style={styles.pointCopy}>
                  <Text style={styles.pointTitle}>{point.title}</Text>
                  <Text style={styles.pointBody}>{point.body}</Text>
                </View>
              </View>
            ))}
          </View>
        </Reveal>

        <Reveal delay={210}>
          <PrimaryButton label="Get Started" onPress={onStart} loading={busy} />
          <Text style={styles.note}>
            Sign in with your Student ID, or register with your school account. iCare
            asks for your password again every time the app is opened.
          </Text>
        </Reveal>
      </ScrollView>
    </ScreenBackground>
  );
}

const styles = StyleSheet.create({
  content: {
    flexGrow: 1,
    paddingHorizontal: 24,
    // The safe-area inset is already applied by ScreenBackground; a fixed 84
    // pushed the button off a short phone and made this screen scroll for no
    // reason.
    paddingTop: spacing.xxl,
    paddingBottom: spacing.xxl,
  },
  brand: { alignItems: 'center' },
  wordmark: {
    fontSize: 46,
    fontFamily: fonts.bold,
    color: colors.brand600,
    marginTop: spacing.sm,
  },
  tagline: {
    fontSize: 15,
    fontStyle: 'italic',
    fontFamily: fonts.regular,
    color: colors.textSecondary,
    opacity: 0.85,
  },
  heading: { alignItems: 'center', marginTop: spacing.xxl },
  title: {
    fontSize: 26,
    fontFamily: fonts.bold,
    color: colors.textPrimary,
    textAlign: 'center',
  },
  subtitle: {
    marginTop: spacing.sm,
    fontSize: 14,
    fontFamily: fonts.regular,
    color: colors.textSecondary,
    textAlign: 'center',
    lineHeight: 21,
  },
  points: { marginTop: spacing.xl, marginBottom: spacing.xl, gap: spacing.sm },
  point: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: spacing.md,
    paddingVertical: spacing.md,
    paddingHorizontal: spacing.lg,
    borderRadius: radii.card,
    backgroundColor: 'rgba(255,255,255,0.55)',
  },
  pointIcon: {
    width: 34,
    height: 34,
    borderRadius: 17,
    backgroundColor: colors.lav100,
    alignItems: 'center',
    justifyContent: 'center',
  },
  pointCopy: { flex: 1 },
  pointTitle: {
    fontSize: 14,
    fontFamily: fonts.semi,
    color: colors.textPrimary,
  },
  pointBody: {
    marginTop: 2,
    fontSize: 12.5,
    fontFamily: fonts.regular,
    color: colors.textSecondary,
    lineHeight: 18,
  },
  note: {
    marginTop: spacing.lg,
    fontSize: 12,
    fontFamily: fonts.regular,
    color: colors.textMuted,
    textAlign: 'center',
    lineHeight: 18,
  },
});
