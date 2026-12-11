import { useRouter } from 'expo-router';
import { useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';

import { ScreenBackground, TopBar } from '../components/ui';
import { colors, fonts, radii, spacing } from '../theme/tokens';

const STEPS = [
  ['Submit', 'Choose confidential or anonymous, pick the topics, describe what happened and attach evidence if it helps. Audio, photos and videos are accepted.'],
  ['Route', 'The topics decide the office that receives it. “Teacher or Personnel Concerns” sends the report to the Dean’s Office.'],
  ['Talk', 'Open the report and use the Conversation tab to reply. Every message reaches the office handling the case.'],
  ['Track', 'The Progress timeline shows each status change, with a plain explanation of what it means.'],
];

const STATUSES = [
  ['Submitted', 'Received and waiting for the office to open it.'],
  ['In Review', 'The office is reading the report and deciding what to do next.'],
  ['In Progress', 'The office is acting on the concern.'],
  ['Awaiting Info', 'The office needs more detail from you in the conversation.'],
  ['Resolved', 'The office considers the concern addressed.'],
  ['Closed', 'The case is closed; the conversation stays readable as a record.'],
];

const SIGN_IN = [
  ['Closing the app signs you out', 'iCare keeps you signed in only while the app is open. When you close it or leave it for another app, the next launch starts on the sign-in screen.'],
  ['This keeps your reports private', 'Your password is never stored on the phone, so a shared phone cannot reopen your reports or messages.'],
  ['Sign in again the same way', 'Use your Student ID and your iCare password. If you forgot it, tap “Forgot password?” on the sign-in screen.'],
];

const TALK = [
  ['Reply in the report', 'Open My Reports, choose the report, then open the Conversation tab. The office that handles the case reads it there.'],
  ['You are told about replies', 'A new reply, a status change or a question for you appears under Updates, and the bell on Home shows a count.'],
  ['Add more information later', 'Send another message in the same conversation. You do not need a new report for a detail that belongs to the same concern.'],
];

const FOLLOW_UP = [
  ['When the report is still open', 'Use the Conversation tab. A message keeps everything in one place.'],
  ['When it is Resolved or Closed', 'Open the report and choose “Submit a follow-up report”. The new report is linked to the earlier one, so the office sees both.'],
  ['When you start a new report', 'On Submit a Concern you can link it to an earlier report under “Related to an earlier report?”. Linking is always optional.'],
];

const TROUBLE = [
  ['A report or reply will not send', 'Check the Wi-Fi connection, then try again. If the message says the server cannot be reached, the school system is probably offline.'],
  ['The evidence will not attach', 'Each file must be 100 MB or smaller, and must be a photo, a video, a recording or a PDF.'],
  ['You cannot sign in', 'Use Forgot password on the sign-in screen. It checks your Student ID against the school record, then lets you set a new password.'],
  ['Something else is wrong', 'Ask an iCare administrator at your school, or mention it in the report conversation so the office handling your case knows.'],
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
          <Text style={styles.cardTitle}>Signing in and staying signed in</Text>
          {SIGN_IN.map(([title, body]) => (
            <View key={title} style={styles.statusRow}>
              <Text style={styles.statusLabel}>{title}</Text>
              <Text style={styles.body}>{body}</Text>
            </View>
          ))}
        </View>

        <View style={styles.card}>
          <Text style={styles.cardTitle}>Talking with school personnel</Text>
          {TALK.map(([title, body]) => (
            <View key={title} style={styles.statusRow}>
              <Text style={styles.statusLabel}>{title}</Text>
              <Text style={styles.body}>{body}</Text>
            </View>
          ))}
        </View>

        <View style={styles.card}>
          <Text style={styles.cardTitle}>Following up on a report</Text>
          {FOLLOW_UP.map(([title, body]) => (
            <View key={title} style={styles.statusRow}>
              <Text style={styles.statusLabel}>{title}</Text>
              <Text style={styles.body}>{body}</Text>
            </View>
          ))}
        </View>

        <View style={styles.card}>
          <Text style={styles.cardTitle}>If something goes wrong</Text>
          {TROUBLE.map(([title, body]) => {
            const expanded = open === title;
            return (
              <View key={title} style={styles.faq}>
                <Pressable
                  onPress={() => setOpen(expanded ? '' : title)}
                  accessibilityRole="button"
                  accessibilityState={{ expanded }}
                  accessibilityLabel={title}
                >
                  <Text style={styles.faqQuestion}>
                    {title} {expanded ? '–' : '+'}
                  </Text>
                </Pressable>
                {expanded ? <Text style={styles.body}>{body}</Text> : null}
              </View>
            );
          })}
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
