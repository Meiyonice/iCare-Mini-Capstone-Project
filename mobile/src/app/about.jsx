import { Ionicons } from '@expo/vector-icons';
import Constants from 'expo-constants';
import { useRouter } from 'expo-router';
import { Platform, ScrollView, StyleSheet, Text, View } from 'react-native';

import { BrandMark, ScreenBackground, TopBar } from '../components/ui';
import { colors, fonts, radii, spacing } from '../theme/tokens';

const PARTS = [
  {
    icon: 'paper-plane-outline',
    title: 'Report a concern',
    body: 'Students send a concern about school life — in their own words, with evidence if they have it.',
  },
  {
    icon: 'shield-checkmark-outline',
    title: 'Choose your privacy',
    body: 'Anonymous reports never carry a name or a Student ID. Confidential reports share your name with the office handling the case only.',
  },
  {
    icon: 'people-outline',
    title: 'Reach the right office',
    body: 'The topic you pick decides which school office receives the report. A concern that involves school personnel goes to the Dean’s Office.',
  },
  {
    icon: 'chatbubbles-outline',
    title: 'Stay in contact',
    body: 'Every report has a conversation with the office handling it, and a timeline of each status change.',
  },
];

function buildLabel() {
  const version =
    Constants.expoConfig?.version || Constants.manifest2?.extra?.expoClient?.version || '1.0.0';
  const code =
    Platform.OS === 'ios'
      ? Constants.expoConfig?.ios?.buildNumber
      : Constants.expoConfig?.android?.versionCode;
  return code ? `${version} (build ${code})` : version;
}

/**
 * What iCare is for, and which build this is.
 *
 * Help & Support answers "how do I…"; this screen answers "what is this app".
 * The two were one alert before, so both repeated each other.
 */
export default function AboutScreen() {
  const router = useRouter();

  return (
    <ScreenBackground variant="compact">
      <TopBar title="About iCare" onBack={() => router.back()} />
      <ScrollView contentContainerStyle={styles.content} showsVerticalScrollIndicator={false}>
        <View style={styles.hero}>
          <BrandMark size={64} />
          <Text style={styles.wordmark}>iCare</Text>
          <Text style={styles.tagline}>You Share, I Care</Text>
        </View>

        <View style={styles.card}>
          <Text style={styles.cardTitle}>Why iCare exists</Text>
          <Text style={styles.body}>
            Many students stay silent about bullying, harassment, unsafe facilities or a
            problem with a teacher. iCare gives them one private place to say what happened,
            and gives the school offices that can help one place to answer.
          </Text>
        </View>

        <Text style={styles.sectionTitle}>What the app does</Text>
        {PARTS.map((part) => (
          <View key={part.title} style={styles.partRow}>
            <View style={styles.partIcon}>
              <Ionicons name={part.icon} size={18} color={colors.brand700} />
            </View>
            <View style={{ flex: 1 }}>
              <Text style={styles.partTitle}>{part.title}</Text>
              <Text style={styles.body}>{part.body}</Text>
            </View>
          </View>
        ))}

        <View style={styles.card}>
          <Text style={styles.cardTitle}>Application information</Text>
          <View style={styles.infoRow}>
            <Text style={styles.infoLabel}>Version</Text>
            <Text style={styles.infoValue}>{buildLabel()}</Text>
          </View>
          <View style={styles.infoRow}>
            <Text style={styles.infoLabel}>Platform</Text>
            <Text style={styles.infoValue}>
              {Platform.OS === 'ios' ? 'iPhone' : Platform.OS === 'android' ? 'Android' : 'Web'}
            </Text>
          </View>
          {Constants.expoConfig?.sdkVersion ? (
            <View style={styles.infoRow}>
              <Text style={styles.infoLabel}>Expo SDK</Text>
              <Text style={styles.infoValue}>{Constants.expoConfig.sdkVersion}</Text>
            </View>
          ) : null}
          <Text style={styles.footnote}>
            iCare is the student app of the iCare reporting and case management system for
            schools. School personnel use the web dashboard for the same reports.
          </Text>
        </View>

        <View style={{ height: spacing.xxl }} />
      </ScrollView>
    </ScreenBackground>
  );
}

const styles = StyleSheet.create({
  content: { paddingHorizontal: spacing.xl },
  hero: { alignItems: 'center', gap: 2, paddingVertical: spacing.lg },
  wordmark: { fontSize: 30, fontFamily: fonts.bold, color: colors.brand700, letterSpacing: 0.5 },
  tagline: {
    fontSize: 14,
    fontFamily: fonts.medium,
    fontStyle: 'italic',
    color: colors.textSecondary,
  },
  card: {
    marginTop: spacing.md,
    padding: spacing.lg,
    borderRadius: radii.card,
    backgroundColor: 'rgba(255,255,255,0.65)',
    gap: spacing.sm,
  },
  cardTitle: { fontSize: 14.5, fontFamily: fonts.semi, color: colors.textPrimary },
  sectionTitle: {
    marginTop: spacing.xl,
    marginBottom: spacing.sm,
    fontSize: 16,
    fontFamily: fonts.bold,
    color: colors.textPrimary,
  },
  body: {
    fontSize: 12.5,
    lineHeight: 19,
    fontFamily: fonts.regular,
    color: colors.textSecondary,
  },
  partRow: { flexDirection: 'row', gap: spacing.md, marginBottom: spacing.md },
  partIcon: {
    width: 34,
    height: 34,
    borderRadius: 17,
    backgroundColor: colors.lav100,
    alignItems: 'center',
    justifyContent: 'center',
  },
  partTitle: { fontSize: 13, fontFamily: fonts.semi, color: colors.textPrimary },
  infoRow: { flexDirection: 'row', justifyContent: 'space-between', gap: spacing.md },
  infoLabel: { fontSize: 12.5, fontFamily: fonts.regular, color: colors.textMuted },
  infoValue: { fontSize: 12.5, fontFamily: fonts.medium, color: colors.textPrimary },
  footnote: {
    marginTop: spacing.sm,
    fontSize: 11.5,
    lineHeight: 17,
    fontFamily: fonts.regular,
    color: colors.textMuted,
  },
});
