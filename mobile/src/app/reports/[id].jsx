import { Ionicons } from '@expo/vector-icons';
import { useAudioPlayer, useAudioPlayerStatus } from 'expo-audio';
import { useFocusEffect, useLocalSearchParams, useRouter } from 'expo-router';
import { useCallback, useRef, useState } from 'react';
import {
  ActivityIndicator,
  Image,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';

import { AppDialog } from '../../components/dialog';
import { EmptyState, ErrorBanner, ScreenBackground, StatusPill, TopBar } from '../../components/ui';
import { api, errorMessage } from '../../lib/api';
import { API_URL } from '../../lib/config';
import { formatDate, formatDateTime } from '../../lib/format';
import { getSession } from '../../lib/session';
import { colors, fonts, radii, shadow, spacing } from '../../theme/tokens';

const KIND_ICON = {
  image: 'image-outline',
  video: 'videocam-outline',
  audio: 'mic-outline',
  document: 'document-attach-outline',
};

/** Play one audio attachment with the token this screen already holds. */
function AudioEvidence({ attachment, token }) {
  const player = useAudioPlayer({
    uri: `${API_URL}${attachment.url}`,
    headers: token ? { Authorization: `Bearer ${token}` } : undefined,
  });
  const status = useAudioPlayerStatus(player);
  const playing = Boolean(status?.playing);

  return (
    <Pressable
      onPress={() => (playing ? player.pause() : player.play())}
      style={styles.audioChip}
      accessibilityRole="button"
      accessibilityLabel={playing ? 'Pause audio evidence' : 'Play audio evidence'}
    >
      <View style={styles.audioPlay}>
        <Ionicons name={playing ? 'pause' : 'play'} size={14} color={colors.white} />
      </View>
      <Text style={styles.attachmentName} numberOfLines={1}>
        {attachment.original_name}
      </Text>
    </Pressable>
  );
}

/**
 * One report, as the student sees it.
 *
 * Two segments instead of one long page: the details (what the report is, what
 * the office is doing, the history) and the conversation. The conversation used
 * to sit at the bottom of a long scroll, which is exactly where a student
 * wanting to reply does not want to be.
 */
export default function ReportDetailScreen() {
  const { id } = useLocalSearchParams();
  const router = useRouter();

  const [report, setReport] = useState(null);
  const [messages, setMessages] = useState([]);
  const [loading, setLoading] = useState(true);
  const [body, setBody] = useState('');
  const [error, setError] = useState('');
  const [sending, setSending] = useState(false);
  const [tab, setTab] = useState('details');
  const [followOpen, setFollowOpen] = useState(false);
  const scrollRef = useRef(null);

  const load = useCallback(async () => {
    setError('');
    const [reportResult, messageResult] = await Promise.all([
      api(`/api/reports/${id}/`),
      api(`/api/reports/${id}/messages/`),
    ]);
    if (reportResult.ok) setReport(reportResult.data);
    else setError(errorMessage(reportResult.data, 'Could not open this report.'));
    if (messageResult.ok) setMessages(messageResult.data);
    setLoading(false);
  }, [id]);

  // Reload whenever the screen regains focus, so a reply that arrived while
  // the student was elsewhere is visible without leaving and re-entering.
  useFocusEffect(
    useCallback(() => {
      load();
    }, [load]),
  );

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
      setReport((current) =>
        current ? { ...current, messages_count: (current.messages_count || 0) + 1 } : current,
      );
      // The newest message is at the bottom; follow the thread.
      setTimeout(() => scrollRef.current?.scrollToEnd?.({ animated: true }), 60);
    } else {
      setError(errorMessage(result.data, 'Could not send the message.'));
    }
  };

  const token = getSession().access;
  const closed = report ? ['resolved', 'closed'].includes(report.status) : false;
  const messageCount = messages.length;

  return (
    <ScreenBackground variant="compact">
      <TopBar title="Report Details" onBack={() => router.back()} />

      {loading ? (
        <ActivityIndicator color={colors.brand700} style={{ marginTop: spacing.xxxl }} />
      ) : !report ? (
        <>
          <View style={{ paddingHorizontal: spacing.xl }}>
            <ErrorBanner message={error} />
          </View>
          <EmptyState title="Report unavailable" message={error} />
        </>
      ) : (
        <View style={{ flex: 1 }}>
          {/* Two clear destinations instead of one endless page. */}
          <View style={styles.segments}>
            {[
              { key: 'details', label: 'Details', icon: 'document-text-outline' },
              {
                key: 'chat',
                label: `Conversation${messageCount ? ` (${messageCount})` : ''}`,
                icon: 'chatbubbles-outline',
              },
            ].map((entry) => {
              const active = tab === entry.key;
              return (
                <Pressable
                  key={entry.key}
                  onPress={() => setTab(entry.key)}
                  style={[styles.segment, active && styles.segmentActive]}
                  accessibilityRole="tab"
                  accessibilityState={{ selected: active }}
                >
                  <Ionicons
                    name={entry.icon}
                    size={15}
                    color={active ? colors.white : colors.brand700}
                  />
                  <Text style={[styles.segmentLabel, active && styles.segmentLabelActive]}>
                    {entry.label}
                  </Text>
                </Pressable>
              );
            })}
          </View>

          {tab === 'details' ? (
            <ScrollView
              contentContainerStyle={styles.content}
              showsVerticalScrollIndicator={false}
            >
              <View style={styles.metaRow}>
                <Text style={styles.reference}>Report {report.reference}</Text>
                <StatusPill status={report.status} label={report.status_label} />
              </View>

              <View style={styles.card}>
                <Text style={styles.reportTitle}>{report.title}</Text>
                <Text style={styles.category}>
                  {(report.categories || []).map((entry) => entry.name).join(' · ')}
                  {report.type_label ? ` · ${report.type_label}` : ''}
                </Text>
                <Text style={styles.submitted}>Submitted {formatDate(report.created_at)}</Text>
                <Text style={styles.description}>{report.description}</Text>
              </View>

              {report.status_meaning ? (
                <View style={styles.statusCard}>
                  <View style={styles.statusHeader}>
                    <Ionicons name="pulse-outline" size={16} color={colors.brand700} />
                    <Text style={styles.statusHeaderText}>What happens now</Text>
                  </View>
                  <Text style={styles.statusMeaning}>{report.status_meaning}</Text>
                  {report.department_name ? (
                    <Text style={styles.department}>Handled by {report.department_name}</Text>
                  ) : null}
                </View>
              ) : null}

              {report.follow_up_of || report.follow_ups?.length ? (
                <View style={styles.card}>
                  <Text style={styles.cardTitle}>Linked reports</Text>
                  {report.follow_up_of ? (
                    <Pressable
                      onPress={() => router.push(`/reports/${report.follow_up_of.id}`)}
                      style={styles.linkRow}
                      accessibilityRole="button"
                    >
                      <Ionicons name="arrow-back-circle-outline" size={16} color={colors.brand700} />
                      <Text style={styles.linkText} numberOfLines={1}>
                        Follow-up of {report.follow_up_of.reference} · {report.follow_up_of.title}
                      </Text>
                      <Ionicons name="chevron-forward" size={14} color={colors.brand600} />
                    </Pressable>
                  ) : null}
                  {(report.follow_ups || []).map((child) => (
                    <Pressable
                      key={child.id}
                      onPress={() => router.push(`/reports/${child.id}`)}
                      style={styles.linkRow}
                      accessibilityRole="button"
                    >
                      <Ionicons name="git-merge-outline" size={16} color={colors.brand700} />
                      <Text style={styles.linkText} numberOfLines={1}>
                        Follow-up {child.reference} · {child.title}
                      </Text>
                      <Ionicons name="chevron-forward" size={14} color={colors.brand600} />
                    </Pressable>
                  ))}
                </View>
              ) : null}

              {report.attachments?.length ? (
                <View style={styles.card}>
                  <Text style={styles.cardTitle}>Evidence</Text>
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
                      ) : attachment.kind === 'audio' ? (
                        <AudioEvidence key={attachment.id} attachment={attachment} token={token} />
                      ) : (
                        <View key={attachment.id} style={styles.attachmentChip}>
                          <Ionicons
                            name={KIND_ICON[attachment.kind] || 'document-attach-outline'}
                            size={16}
                            color={colors.brand700}
                          />
                          <Text style={styles.attachmentName} numberOfLines={1}>
                            {attachment.original_name}
                          </Text>
                        </View>
                      ),
                    )}
                  </View>
                </View>
              ) : null}

              <Text style={styles.sectionTitle}>Progress</Text>

              {/* What the status means and when it changed. The API leaves out
                  staff notes here on purpose, so this is safe for the reporter. */}
              <View style={styles.card}>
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
                  <Text style={styles.muted}>
                    Status changes will appear here as the office works on your report.
                  </Text>
                )}
              </View>

              {closed ? (
                <View style={styles.followCard}>
                  <View style={styles.followHeader}>
                    <Ionicons name="refresh-circle-outline" size={18} color={colors.brand700} />
                    <Text style={styles.followTitle}>
                      Is the concern still happening?
                    </Text>
                  </View>
                  <Text style={styles.followText}>
                    This report was {report.status_label?.toLowerCase() || 'closed'}. Submit a
                    follow-up if it continues or if something new happened. The earlier report
                    and this conversation stay as they are.
                  </Text>
                  <Pressable
                    onPress={() => setFollowOpen(true)}
                    style={styles.followButton}
                    accessibilityRole="button"
                  >
                    <Text style={styles.followButtonLabel}>Submit a follow-up report</Text>
                    <Ionicons name="arrow-forward" size={15} color={colors.white} />
                  </Pressable>
                </View>
              ) : null}

              <View style={{ height: spacing.xxl }} />
            </ScrollView>
          ) : (
            <>
              <ScrollView
                ref={scrollRef}
                contentContainerStyle={styles.chatContent}
                keyboardShouldPersistTaps="handled"
                keyboardDismissMode="interactive"
                showsVerticalScrollIndicator={false}
                onContentSizeChange={() =>
                  scrollRef.current?.scrollToEnd?.({ animated: false })
                }
              >
                <View style={styles.chatIntro}>
                  <Ionicons name="lock-closed-outline" size={13} color={colors.textMuted} />
                  <Text style={styles.chatIntroText}>
                    Only you and the office handling this report can read this conversation.
                  </Text>
                </View>

                {messages.length === 0 ? (
                  <Text style={styles.muted}>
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
                        <Text style={[styles.bubbleAuthor, mine && styles.bubbleAuthorMine]}>
                          {message.sender_name}
                        </Text>
                        <Text style={[styles.bubbleBody, mine && styles.bubbleBodyMine]}>
                          {message.body}
                        </Text>
                        <Text style={[styles.bubbleTime, mine && styles.bubbleTimeMine]}>
                          {formatDateTime(message.created_at)}
                        </Text>
                      </View>
                    );
                  })
                )}
              </ScrollView>

              {closed ? (
                <View style={styles.closedNote}>
                  <View style={styles.closedNoteRow}>
                    <Ionicons name="lock-closed-outline" size={16} color={colors.textMuted} />
                    <Text style={styles.closedNoteText}>
                      This conversation is closed because the report was{' '}
                      {report.status_label?.toLowerCase() || 'closed'}.
                    </Text>
                  </View>
                  <Pressable
                    onPress={() => setFollowOpen(true)}
                    style={styles.closedAction}
                    accessibilityRole="button"
                  >
                    <Text style={styles.closedActionText}>Report a follow-up</Text>
                    <Ionicons name="chevron-forward" size={14} color={colors.brand700} />
                  </Pressable>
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
                    accessibilityLabel="Reply to the office handling your report"
                    returnKeyType="send"
                    onSubmitEditing={send}
                  />
                  <Pressable
                    onPress={send}
                    style={styles.sendButton}
                    disabled={sending || !body.trim()}
                    accessibilityRole="button"
                    accessibilityLabel="Send reply"
                  >
                    {sending ? (
                      <ActivityIndicator color={colors.white} size="small" />
                    ) : (
                      <Ionicons name="send" size={18} color={colors.white} />
                    )}
                  </Pressable>
                </View>
              )}
            </>
          )}
        </View>
      )}

      <AppDialog
        visible={followOpen}
        icon="git-merge-outline"
        title="Submit a follow-up"
        message={`This opens a new report linked to ${report?.reference}. You can describe what changed, and the office still sees the earlier report and this conversation.`}
        confirmLabel="Continue"
        cancelLabel="Cancel"
        onCancel={() => setFollowOpen(false)}
        onConfirm={() => {
          setFollowOpen(false);
          router.push(`/submit?related=${report?.id}`);
        }}
      />
    </ScreenBackground>
  );
}

const styles = StyleSheet.create({
  segments: {
    flexDirection: 'row',
    gap: spacing.xs,
    marginHorizontal: spacing.xl,
    marginBottom: spacing.md,
    padding: 3,
    borderRadius: radii.pill,
    backgroundColor: 'rgba(255,255,255,0.55)',
  },
  segment: {
    flex: 1,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 6,
    paddingVertical: 9,
    borderRadius: radii.pill,
  },
  segmentActive: { backgroundColor: colors.brand700 },
  segmentLabel: { fontSize: 12.5, fontFamily: fonts.semi, color: colors.brand700 },
  segmentLabelActive: { color: colors.white },
  content: { paddingHorizontal: spacing.xl },
  metaRow: { flexDirection: 'row', alignItems: 'center', gap: spacing.md, flexWrap: 'wrap' },
  reference: { fontSize: 18, fontFamily: fonts.bold, color: colors.textPrimary },
  card: {
    marginTop: spacing.md,
    backgroundColor: 'rgba(255,255,255,0.6)',
    borderRadius: radii.card,
    padding: spacing.lg,
    gap: spacing.sm,
    ...shadow.card,
  },
  cardTitle: { fontSize: 13.5, fontFamily: fonts.semi, color: colors.textPrimary },
  reportTitle: { fontSize: 17, fontFamily: fonts.semi, color: colors.textPrimary },
  category: { fontSize: 13, fontFamily: fonts.medium, color: colors.brand700 },
  submitted: { fontSize: 11.5, fontFamily: fonts.regular, color: colors.textMuted },
  description: {
    fontSize: 14,
    fontFamily: fonts.regular,
    color: colors.textSecondary,
    lineHeight: 21,
  },
  statusCard: {
    marginTop: spacing.md,
    padding: spacing.lg,
    borderRadius: radii.card,
    backgroundColor: 'rgba(92,53,152,0.1)',
    gap: 4,
  },
  statusHeader: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  statusHeaderText: { fontSize: 12.5, fontFamily: fonts.semi, color: colors.brand700 },
  statusMeaning: {
    fontSize: 13,
    lineHeight: 20,
    fontFamily: fonts.regular,
    color: colors.textSecondary,
  },
  department: { fontSize: 11.5, fontFamily: fonts.medium, color: colors.textMuted },
  linkRow: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 4 },
  linkText: { flex: 1, fontSize: 12.5, fontFamily: fonts.medium, color: colors.brand700 },
  attachments: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
  attachmentImage: { width: 96, height: 96, borderRadius: radii.sm },
  attachmentChip: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    backgroundColor: 'rgba(255,255,255,0.7)',
    borderRadius: radii.sm,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.sm,
    maxWidth: 220,
  },
  audioChip: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    backgroundColor: 'rgba(255,255,255,0.8)',
    borderRadius: radii.sm,
    paddingRight: spacing.md,
    paddingVertical: 6,
    paddingLeft: 6,
    maxWidth: 230,
  },
  audioPlay: {
    width: 28,
    height: 28,
    borderRadius: 14,
    backgroundColor: colors.brand700,
    alignItems: 'center',
    justifyContent: 'center',
  },
  attachmentName: { flex: 1, fontSize: 12, fontFamily: fonts.regular, color: colors.textSecondary },
  sectionTitle: {
    marginTop: spacing.xxl,
    marginBottom: spacing.xs,
    fontSize: 16,
    fontFamily: fonts.bold,
    color: colors.textPrimary,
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
  timelineLabel: { fontSize: 12.5, fontFamily: fonts.semi, color: colors.textPrimary },
  timelineTime: { fontSize: 11, fontFamily: fonts.regular, color: colors.textMuted },
  timelineMeaning: {
    marginTop: 2,
    fontSize: 12,
    lineHeight: 18,
    fontFamily: fonts.regular,
    color: colors.textSecondary,
  },
  muted: {
    fontSize: 13,
    fontFamily: fonts.regular,
    color: colors.textSecondary,
    marginBottom: spacing.lg,
  },
  followCard: {
    marginTop: spacing.xl,
    padding: spacing.lg,
    borderRadius: radii.card,
    backgroundColor: 'rgba(255,255,255,0.72)',
    borderWidth: 1,
    borderColor: colors.brand600,
    gap: spacing.sm,
  },
  followHeader: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  followTitle: { fontSize: 13.5, fontFamily: fonts.semi, color: colors.textPrimary },
  followText: {
    fontSize: 12.5,
    lineHeight: 18,
    fontFamily: fonts.regular,
    color: colors.textSecondary,
  },
  followButton: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 6,
    marginTop: 4,
    paddingVertical: 12,
    borderRadius: radii.sm,
    backgroundColor: colors.brand700,
  },
  followButtonLabel: { fontSize: 13, fontFamily: fonts.semi, color: colors.white },
  chatContent: { paddingHorizontal: spacing.xl, paddingBottom: spacing.lg },
  chatIntro: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    marginBottom: spacing.md,
  },
  chatIntroText: {
    flex: 1,
    fontSize: 11,
    fontFamily: fonts.regular,
    color: colors.textMuted,
    lineHeight: 15,
  },
  bubble: {
    borderRadius: radii.card,
    paddingHorizontal: spacing.lg,
    paddingVertical: spacing.md,
    marginBottom: spacing.md,
    maxWidth: '88%',
  },
  // The student's own bubble is the solid purple one, so every line of text on
  // it is white — dark text on brand purple was unreadable.
  bubbleMine: { backgroundColor: colors.brand700, alignSelf: 'flex-end' },
  bubbleTheirs: {
    backgroundColor: 'rgba(255,255,255,0.85)',
    alignSelf: 'flex-start',
    borderWidth: 1,
    borderColor: colors.lav400,
  },
  bubbleAuthor: {
    fontSize: 11,
    fontFamily: fonts.semi,
    color: colors.brand700,
    marginBottom: 2,
  },
  bubbleAuthorMine: { color: colors.lav100 },
  bubbleBody: {
    fontSize: 14,
    fontFamily: fonts.regular,
    color: colors.textPrimary,
    lineHeight: 20,
  },
  bubbleBodyMine: { color: colors.white },
  bubbleTime: { marginTop: 4, fontSize: 10, fontFamily: fonts.regular, color: colors.textMuted },
  bubbleTimeMine: { color: 'rgba(255,255,255,0.78)' },
  closedNote: {
    gap: spacing.sm,
    marginHorizontal: spacing.xl,
    marginBottom: spacing.lg,
    paddingVertical: spacing.md,
    paddingHorizontal: spacing.lg,
    borderRadius: radii.sm,
    backgroundColor: 'rgba(255,255,255,0.7)',
  },
  closedNoteRow: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: spacing.sm,
  },
  closedNoteText: {
    flex: 1,
    fontSize: 12,
    fontFamily: fonts.regular,
    color: colors.textSecondary,
    lineHeight: 18,
  },
  closedAction: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 4,
    paddingVertical: 10,
    borderRadius: radii.sm,
    backgroundColor: colors.surfaceRaised,
  },
  closedActionText: { fontSize: 12, fontFamily: fonts.semi, color: colors.brand700 },
  composer: {
    flexDirection: 'row',
    alignItems: 'flex-end',
    gap: spacing.sm,
    marginHorizontal: spacing.xl,
    marginBottom: spacing.lg,
    paddingHorizontal: spacing.sm,
    paddingVertical: spacing.sm,
    backgroundColor: colors.surfaceRaised,
    borderRadius: radii.card,
  },
  composerInput: {
    flex: 1,
    maxHeight: 110,
    minHeight: 40,
    backgroundColor: colors.surfaceInput,
    borderRadius: radii.input,
    paddingHorizontal: spacing.lg,
    paddingTop: 10,
    paddingBottom: 10,
    fontSize: 14,
    fontFamily: fonts.regular,
    color: colors.textPrimary,
  },
  sendButton: {
    width: 42,
    height: 42,
    borderRadius: 21,
    backgroundColor: colors.brand700,
    alignItems: 'center',
    justifyContent: 'center',
  },
});
