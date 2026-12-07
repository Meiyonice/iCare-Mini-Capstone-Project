import { useRouter } from 'expo-router';
import { useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';

import { ScreenBackground, TopBar } from '../components/ui';
import { colors, fonts, radii, spacing } from '../theme/tokens';

const STEPS = [
  ['Submit', 'Choose confidential or anonymous, add tags, describe what happened and attach evidence if it helps.'],
  ['Route', 'The tags decide the office that receives it. Choosing “staff involved” sends it to the Dean’s Office.'],
  ['Track', 'The status timeline and the conversation in the report show every step the office takes.'],
];

const STATUSES = [
  ['Submitted', 'Received and waiting for the office to open it.'],
  ['In Review', 'The office is reading the report and deciding what to do next.'],
  ['In Progress', 'The office is acting on the concern.'],
  ['Awaiting Info', 'The office needs more detail from you in the conversation.'],
  ['Resolved', 'The office considers the concern addressed.'],
  ['Closed', 'The case is closed; the conversation stays readable as a record.'],
];

const FAQ = [
  [
    'Can anyone find out who sent an anonymous report?',
    'No. An anonymous report carries no name, Account ID or Student ID in any staff screen, notification or export. If staff need to reply, they answer inside the report conversation.',
  ],
  [
    'Which office receives my report?',
    'The tags you pick decide that. Each tag belongs to one or two offices, and the first office for your first tag takes responsibility.',
  ],
  [
    'Who can read my name?',
    'Only the office handling a confidential report, and administrators. A coordinating office sees that a student reported but not who.',
  ],
  [
    'How do I follow up?',
    'Open the report and use its conversation. Every message reaches the office handling the case, and you are notified when the status changes.',
  ],
  [
    'What do I do if I cannot sign in?',
    'Use Forgot password on the sign-in screen. It verifies your Student ID against the school record and lets you set a new password.',
  ],
];

export default function HelpScreen() {
  const router = useRouter();
  const [open, setOpen] = useState('');

  return (
    <ScreenBackground>
      <TopBar title="" onBack={() => router.back()} />
      <ScrollView
        contentContainerStyle={styles.content}
        showsVerticalScrollIndicator={false}
      >
        <Text style={styles.title}>Help &amp; Support</Text>
        <Text style={styles.subtitle}>
          How iCare works, what each status means, and who to ask.
        </Text>

        <View style={styles.card}>
          <Text style={styles.cardTitle}>Submitting a report</Text>
          {STEPS.map(([title, body], index) => (
            <View key={title} style={styles.step}>
              <View style={styles.stepNumber}>
                <Text style={styles.stepNumberText}>{index + 1}</Text>
              </View>
              <View style={styles.stepBody}>
                <Text style={styles.stepTitle}>{title}</Text>
                <Text style={styles.body}>{body}</Text>
              </View>
            </View>
          ))}
        </View>

        <View style={styles.card}>
          <Text style={styles.cardTitle}>What each status means</Text>
          {STATUSES.map(([label, meaning]) => (
            <View key={label} style={styles.statusRow}>
              <Text style={styles.statusLabel}>{label}</Text>
              <Text style={styles.body}>{meaning}</Text>
            </View>
          ))}
        </View>

        <View style={styles.card}>
          <Text style={styles.cardTitle}>How anonymity works</Text>
          <Text style={styles.body}>
            An anonymous report never carries your name, Account ID or Student ID to staff.
            A confidential report shows your name to the office handling the case only.
            Photos you attach are re-encoded, which removes location metadata.
          </Text>
        </View>

        <View style={styles.card}>
          <Text style={styles.cardTitle}>Frequently asked questions</Text>
          {FAQ.map(([question, answer]) => {
            const expanded = open === question;
            return (
              <View key={question} style={styles.faq}>
                <Pressable
                  onPress={() => setOpen(expanded ? '' : question)}
                  accessibilityRole="button"
                  accessibilityState={{ expanded }}
                  accessibilityLabel={question}
                >
                  <Text style={styles.faqQuestion}>
                    {question} {expanded ? '–' : '+'}
                  </Text>
                </Pressable>
                {expanded ? <Text style={styles.body}>{answer}</Text> : null}
              </View>
            );
          })}
        </View>

        <View style={styles.card}>
          <Text style={styles.cardTitle}>Need more help?</Text>
          <Text style={styles.body}>
            For problems with your account, contact the Guidance Office — they hold the iCare
            administrator contact for the school. For a case, reply in the report’s
            conversation so the message reaches the office handling it.
          </Text>
        </View>
      </ScrollView>
    </ScreenBackground>
  );
}

const styles = StyleSheet.create({
  content: {
    paddingHorizontal: spacing.lg,
    paddingBottom: spacing.xxxl,
    gap: spacing.md,
  },
  title: {
    fontSize: 26,
    fontFamily: fonts.bold,
    color: colors.textPrimary,
  },
  subtitle: {
    marginTop: -4,
    fontSize: 14,
    lineHeight: 20,
    fontFamily: fonts.regular,
    color: colors.textSecondary,
  },
  card: {
    padding: spacing.lg,
    borderRadius: radii.card,
    backgroundColor: 'rgba(255,255,255,0.62)',
    gap: spacing.sm,
  },
  cardTitle: {
    fontSize: 15,
    fontFamily: fonts.semi,
    color: colors.textPrimary,
  },
  body: {
    fontSize: 12.5,
    lineHeight: 19,
    fontFamily: fonts.regular,
    color: colors.textSecondary,
  },
  step: { flexDirection: 'row', gap: spacing.md },
  stepNumber: {
    width: 22,
    height: 22,
    borderRadius: 11,
    backgroundColor: colors.brand700,
    alignItems: 'center',
    justifyContent: 'center',
  },
  stepNumberText: { fontSize: 11, fontFamily: fonts.semi, color: colors.white },
  stepBody: { flex: 1, gap: 2 },
  stepTitle: { fontSize: 12.5, fontFamily: fonts.semi, color: colors.textPrimary },
  statusRow: { gap: 2 },
  statusLabel: { fontSize: 12.5, fontFamily: fonts.semi, color: colors.brand700 },
  faq: { gap: 2, paddingTop: 4 },
  faqQuestion: {
    fontSize: 12.5,
    fontFamily: fonts.medium,
    color: colors.textPrimary,
    lineHeight: 18,
  },
});
