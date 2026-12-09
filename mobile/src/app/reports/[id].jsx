import { Ionicons } from '@expo/vector-icons';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { useCallback, useEffect, useState } from 'react';
import {
  ActivityIndicator,
  Image,
  KeyboardAvoidingView,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';

import { EmptyState, ErrorBanner, ScreenBackground, StatusPill, TopBar } from '../../components/ui';
import { api, errorMessage } from '../../lib/api';
import { API_URL } from '../../lib/config';
import { formatDate, formatDateTime } from '../../lib/format';
import { getSession } from '../../lib/session';
import { colors, fonts, radii, shadow, spacing } from '../../theme/tokens';

export default function ReportDetailScreen() {
  const { id } = useLocalSearchParams();
  const router = useRouter();

  const [report, setReport] = useState(null);
  const [messages, setMessages] = useState([]);
  const [loading, setLoading] = useState(true);
  const [body, setBody] = useState('');
  const [error, setError] = useState('');
  const [sending, setSending] = useState(false);

  const load = useCallback(async () => {
    const [reportResult, messageResult] = await Promise.all([
      api(`/api/reports/${id}/`),
      api(`/api/reports/${id}/messages/`),
    ]);
    if (reportResult.ok) setReport(reportResult.data);
    else setError(errorMessage(reportResult.data, 'Could not open this report.'));
    if (messageResult.ok) setMessages(messageResult.data);
    setLoading(false);
  }, [id]);

  useEffect(() => {
    load();
  }, [load]);

  const send = async () => {
    if (!body.trim()) return;
    setSending(true);
    setError('');
    const result = await api(`/api/reports/${id}/messages/`, {
      method: 'POST',
      body: { body: body.trim() },
    });
    setSending(false);
    if (result.ok) {
      setMessages((current) => [...current, result.data]);
      setBody('');
    } else {
      setError(errorMessage(result.data, 'Could not send the message.'));
    }
  };

  const token = getSession().access;

  return (
    <ScreenBackground variant="compact">
      <TopBar title="Report Details" onBack={() => router.back()} />

      {loading ? (
        <ActivityIndicator color={colors.brand700} style={{ marginTop: spacing.xxxl }} />
      ) : !report ? (
        <>
          <ErrorBanner message={error} />
          <EmptyState title="Report unavailable" message={error} />
        </>
      ) : (
        <KeyboardAvoidingView
          style={{ flex: 1 }}
          behavior={Platform.OS === 'ios' ? 'padding' : undefined}
        >
          <ScrollView
            contentContainerStyle={styles.content}
            keyboardShouldPersistTaps="handled"
            showsVerticalScrollIndicator={false}
          >
            <View style={styles.metaRow}>
              <Text style={styles.reference}>Report {report.reference}</Text>
              <StatusPill status={report.status} label={report.status_label} />
            </View>
            <Text style={styles.category}>
              {(report.categories || []).map((entry) => entry.name).join(' · ')}
              {report.type_label ? ` · ${report.type_label}` : ''}
            </Text>
            <Text style={styles.submitted}>Submitted {formatDate(report.created_at)}</Text>

            <View style={styles.card}>
              <Text style={styles.reportTitle}>{report.title}</Text>
              <Text style={styles.description}>{report.description}</Text>
            </View>

            {report.attachments?.length ? (
              <View style={styles.attachments}>
                {report.attachments.map((attachment) =>
                  attachment.kind === 'image' ? (
                    <Image
                      key={attachment.id}
                      source={{
                        uri: `${API_URL}${attachment.url}`,
                        headers: token ? { Authorization: `Bearer ${token}` } : {},
                      }}
                      style={styles.attachmentImage}
                    />
                  ) : (
                    <View key={attachment.id} style={styles.attachmentChip}>
                      <Ionicons name="document-attach-outline" size={16} color={colors.brand700} />
                      <Text style={styles.attachmentName} numberOfLines={1}>
                        {attachment.original_name}
                      </Text>
                    </View>
                  ),
                )}
              </View>
            ) : null}

            <Text style={styles.sectionTitle}>Progress</Text>

            {/* What the status means and when it changed. The API leaves out
                staff notes here on purpose, so this is safe for the reporter. */}
            <View style={styles.card}>
              {report.status_meaning ? (
                <Text style={styles.statusMeaning}>{report.status_meaning}</Text>
              ) : null}

              {(report.status_timeline || []).length ? (
                <View style={styles.timeline}>
                  {report.status_timeline.map((entry, index) => (
                    <View key={`${entry.status}-${index}`} style={styles.timelineRow}>
                      <View style={styles.timelineMarker}>
                        <View style={styles.timelineDot} />
                        {index < report.status_timeline.length - 1 ? (
                          <View style={styles.timelineLine} />
                        ) : null}
                      </View>
                      <View style={styles.timelineBody}>
                        <Text style={styles.timelineLabel}>{entry.label}</Text>
                        <Text style={styles.timelineTime}>{formatDateTime(entry.at)}</Text>
                        {entry.meaning ? (
                          <Text style={styles.timelineMeaning}>{entry.meaning}</Text>
                        ) : null}
                      </View>
                    </View>
                  ))}
                </View>
              ) : (
                <Text style={styles.noMessages}>
                  Status changes will appear here as the office works on your report.
                </Text>
              )}
            </View>

            <Text style={styles.sectionTitle}>Conversation</Text>

            {messages.length === 0 ? (
              <Text style={styles.noMessages}>
                No replies yet. School staff will respond here.
              </Text>
            ) : (
              messages.map((message) => {
                const mine = message.sender_role === 'student';
                return (
                  <View
                    key={message.id}
                    style={[styles.bubble, mine ? styles.bubbleMine : styles.bubbleTheirs]}
                  >
                    <Text style={styles.bubbleAuthor}>{message.sender_name}</Text>
                    <Text style={styles.bubbleBody}>{message.body}</Text>
                    <Text style={styles.bubbleTime}>{formatDateTime(message.created_at)}</Text>
                  </View>
                );
              })
            )}

            <ErrorBanner message={error} />
          </ScrollView>

          {['resolved', 'closed'].includes(report.status) ? (
            <View style={styles.closedNote}>
              <Ionicons name="lock-closed-outline" size={16} color={colors.textMuted} />
              <Text style={styles.closedNoteText}>
                This conversation is closed because the report was{' '}
                {report.status_label.toLowerCase()}. Submit a new report if you need
                to raise it again.
              </Text>
            </View>
          ) : (
            <View style={styles.composer}>
              <TextInput
                style={styles.composerInput}
                placeholder="Write a reply…"
                placeholderTextColor={colors.textMuted}
                value={body}
                onChangeText={setBody}
                multiline
                accessibilityLabel="Reply to your case handler"
              />
              <Pressable
                onPress={send}
                style={styles.sendButton}
                disabled={sending || !body.trim()}
                accessibilityLabel="Send reply"
              >
                <Ionicons name="send" size={18} color={colors.white} />
              </Pressable>
            </View>
          )}
        </KeyboardAvoidingView>
      )}
    </ScreenBackground>
  );
}

const styles = StyleSheet.create({
  content: { paddingHorizontal: spacing.xl, paddingBottom: spacing.xl },
  metaRow: { flexDirection: 'row', alignItems: 'center', gap: spacing.md, flexWrap: 'wrap' },
  reference: { fontSize: 18, fontFamily: fonts.bold, color: colors.textPrimary },
  category: {
    marginTop: 4,
    fontSize: 13,
    fontFamily: fonts.medium,
    color: colors.brand700,
  },
  submitted: {
    marginTop: 2,
    marginBottom: spacing.lg,
    fontSize: 12,
    fontFamily: fonts.regular,
    color: colors.textMuted,
  },
  card: {
    backgroundColor: 'rgba(255,255,255,0.6)',
    borderRadius: radii.card,
    padding: spacing.lg,
    ...shadow.card,
  },
  reportTitle: { fontSize: 16, fontFamily: fonts.semi, color: colors.textPrimary },
  description: {
    marginTop: spacing.sm,
    fontSize: 14,
    fontFamily: fonts.regular,
    color: colors.textSecondary,
    lineHeight: 21,
  },
  attachments: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm, marginTop: spacing.md },
  attachmentImage: { width: 96, height: 96, borderRadius: radii.sm },
  attachmentChip: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    backgroundColor: 'rgba(255,255,255,0.6)',
    borderRadius: radii.sm,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.sm,
    maxWidth: 200,
  },
  attachmentName: { fontSize: 12, fontFamily: fonts.regular, color: colors.textSecondary },
  sectionTitle: {
    marginTop: spacing.xxl,
    marginBottom: spacing.md,
    fontSize: 17,
    fontFamily: fonts.bold,
    color: colors.textPrimary,
  },
  statusMeaning: {
    fontSize: 13,
    lineHeight: 20,
    fontFamily: fonts.regular,
    color: colors.textSecondary,
  },
  timeline: { gap: 0 },
  timelineRow: { flexDirection: 'row', gap: 10 },
  timelineMarker: { alignItems: 'center', width: 12 },
  timelineDot: {
    width: 9,
    height: 9,
    borderRadius: 5,
    marginTop: 5,
    backgroundColor: colors.brand600,
  },
  timelineLine: {
    flex: 1,
    width: 1.5,
    marginTop: 2,
    marginBottom: 2,
    backgroundColor: colors.lav400,
  },
  timelineBody: { flex: 1, paddingBottom: 12, gap: 1 },
  timelineLabel: {
    fontSize: 12.5,
    fontFamily: fonts.semi,
    color: colors.textPrimary,
  },
  timelineTime: {
    fontSize: 11,
    fontFamily: fonts.regular,
    color: colors.textMuted,
  },
  timelineMeaning: {
    marginTop: 2,
    fontSize: 12,
    lineHeight: 18,
    fontFamily: fonts.regular,
    color: colors.textSecondary,
  },
  noMessages: {
    fontSize: 13,
    fontFamily: fonts.regular,
    color: colors.textSecondary,
    marginBottom: spacing.lg,
  },
  bubble: {
    borderRadius: radii.card,
    padding: spacing.lg,
    marginBottom: spacing.md,
    maxWidth: '92%',
  },
  bubbleMine: { backgroundColor: colors.brand700, alignSelf: 'flex-end' },
  bubbleTheirs: { backgroundColor: 'rgba(255,255,255,0.75)', alignSelf: 'flex-start' },
  bubbleAuthor: {
    fontSize: 11,
    fontFamily: fonts.semi,
    color: colors.brand700,
    marginBottom: 2,
  },
  bubbleBody: { fontSize: 14, fontFamily: fonts.regular, color: colors.textPrimary, lineHeight: 20 },
  bubbleTime: { marginTop: 4, fontSize: 10, fontFamily: fonts.regular, color: colors.textMuted },
  closedNote: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
    marginHorizontal: spacing.xl,
    marginBottom: spacing.lg,
    paddingVertical: spacing.md,
    paddingHorizontal: spacing.lg,
    borderRadius: radii.sm,
    backgroundColor: 'rgba(255,255,255,0.55)',
  },
  closedNoteText: {
    flex: 1,
    fontSize: 12,
    fontFamily: fonts.regular,
    color: colors.textSecondary,
    lineHeight: 18,
  },
  composer: {
    flexDirection: 'row',
    alignItems: 'flex-end',
    gap: spacing.sm,
    paddingHorizontal: spacing.xl,
    paddingVertical: spacing.md,
    backgroundColor: colors.surfaceRaised,
    borderTopLeftRadius: radii.card,
    borderTopRightRadius: radii.card,
  },
  composerInput: {
    flex: 1,
    maxHeight: 110,
    minHeight: 44,
    backgroundColor: colors.surfaceInput,
    borderRadius: radii.input,
    paddingHorizontal: spacing.lg,
    paddingTop: 12,
    paddingBottom: 12,
    fontSize: 14,
    fontFamily: fonts.regular,
    color: colors.textPrimary,
  },
  sendButton: {
    width: 46,
    height: 46,
    borderRadius: 23,
    backgroundColor: colors.brand700,
    alignItems: 'center',
    justifyContent: 'center',
  },
});
