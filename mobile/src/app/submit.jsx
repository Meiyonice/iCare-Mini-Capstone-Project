import { Ionicons } from '@expo/vector-icons';
import * as ImagePicker from 'expo-image-picker';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { useEffect, useRef, useState } from 'react';
import {
  ActivityIndicator,
  Image,
  Modal,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';

import AudioRecorder from '../components/AudioRecorder';
import { AppDialog } from '../components/dialog';
import { ErrorBanner, PrimaryButton, ScreenBackground, StatusPill, TopBar } from '../components/ui';
import VideoPlayer from '../components/VideoPlayer';
import { api, errorMessage } from '../lib/api';
import { beginNativeActivity, endNativeActivity } from '../lib/nativeActivity';
import { MAX_EVIDENCE_BYTES, MAX_EVIDENCE_MB, prepareUpload } from '../lib/evidence';
import { formatDate } from '../lib/format';
import { markReportsDirty } from '../lib/refresh';
import { colors, fonts, radii, shadow, spacing } from '../theme/tokens';

const TYPES = [
  {
    key: 'anonymous',
    icon: 'happy-outline',
    title: 'Anonymous',
    description:
      'Nobody can see your name, your Account ID or your Student ID — not the office, not an administrator.',
  },
  {
    key: 'confidential',
    icon: 'lock-closed-outline',
    title: 'Confidential',
    description:
      'Your name is shared with the office that handles your report, so they can reach you.',
  },
];

// The one tag that means "a teacher or a staff member is involved". It already
// routes the report to the Dean's Office, so asking a separate yes/no question
// asked the student the same thing twice.
const PERSONNEL_SLUG = 'personnel-concerns';

// Matches the backend's per-report cap, so the limit is explained before the
// upload instead of coming back as a validation error.
const MAX_ATTACHMENTS = 10;

const KIND_ICON = {
  image: 'image-outline',
  video: 'videocam-outline',
  audio: 'mic-outline',
};

/**
 * Submit a concern.
 *
 * Two steps: what the report is (type, tags, and whether it continues an
 * earlier concern), then the details and the evidence. The tags are the
 * routing: the backend takes the offices those tags belong to and sends the
 * report there. Nothing here decides which office sees it, and the student
 * never picks a person.
 */
export default function SubmitConcernScreen() {
  const router = useRouter();
  const params = useLocalSearchParams();
  const [step, setStep] = useState(1);
  const [reportType, setReportType] = useState('anonymous');
  const [categories, setCategories] = useState([]);
  const [selected, setSelected] = useState([]);
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [attachments, setAttachments] = useState([]);
  const [audioOpen, setAudioOpen] = useState(false);
  const [error, setError] = useState('');

  // Follow-up support: the earlier report this one continues, if any.
  const [previous, setPrevious] = useState([]);
  const [related, setRelated] = useState(null);
  const [pickerOpen, setPickerOpen] = useState(false);
  // The image picked for a report, opened in full.
  const [fullImage, setFullImage] = useState(null);

  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(null);
  const scrollRef = useRef(null);

  useEffect(() => {
    (async () => {
      const [categoryResult, reportResult] = await Promise.all([
        api('/api/reports/categories/'),
        api('/api/reports/?ordering=-created_at'),
      ]);
      if (categoryResult.ok) setCategories(categoryResult.data);
      if (reportResult.ok) {
        const own = reportResult.data.results || [];
        setPrevious(own);
        // Coming from a closed report ("Report a follow-up") preselects it.
        if (params.related) {
          const match = own.find((entry) => String(entry.id) === String(params.related));
          if (match) {
            setRelated(match);
            // A follow-up of a confidential report must also be confidential,
            // or the backend would reject it.
            if (match.report_type === 'confidential') {
              setReportType('confidential');
            }
            setStep(2);
          }
        }
      }
    })();
    // `params.related` only matters on the first load.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const staffInvolved = selected.some((tag) => tag.slug === PERSONNEL_SLUG);

  // Step 1 is long, so Next used to leave the second step scrolled to the
  // bottom: "Describe your concern…" was already above the screen. Each step
  // now begins at its own top.
  useEffect(() => {
    scrollRef.current?.scrollTo({ y: 0, animated: false });
  }, [step]);

  const toggleTag = (tag) =>
    setSelected((current) =>
      current.some((entry) => entry.id === tag.id)
        ? current.filter((entry) => entry.id !== tag.id)
        : [...current, tag],
    );

  const pick = async (kind) => {
    if (kind === 'audio') {
      setAudioOpen(true);
      return;
    }
    // The permission dialog and the picker open a native activity that covers
    // the app; keep the session alive while they are open.
    beginNativeActivity();
    try {
      const permission = await ImagePicker.requestMediaLibraryPermissionsAsync();
      if (!permission.granted) {
        setError('Photo access is needed to attach evidence. Allow it in your phone settings.');
        return;
      }
      const result = await ImagePicker.launchImageLibraryAsync({
        mediaTypes: kind === 'image' ? ['images'] : ['videos'],
        quality: 0.7,
        // A concern can have several photos or clips. The old picker closed after
        // one file, so a second upload meant opening it again.
        allowsMultipleSelection: true,
        selectionLimit: 10,
        videoMaxDuration: 300,
      });
      if (result.canceled || !result.assets?.length) return;

      const room = MAX_ATTACHMENTS - attachments.length;
      if (room <= 0) {
        setError(`A report can carry at most ${MAX_ATTACHMENTS} files.`);
        return;
      }

      const picked = result.assets.slice(0, room).map((asset, index) => ({
        uri: asset.uri,
        name: asset.fileName || `${kind}-${Date.now()}-${index}`,
        type: asset.mimeType || (kind === 'image' ? 'image/jpeg' : 'video/mp4'),
        size: asset.fileSize,
        kind,
      }));
      const oversized = picked.find(
        (asset) => Number.isFinite(asset.size) && asset.size > MAX_EVIDENCE_BYTES,
      );
      if (oversized) {
        setError(
          `"${oversized.name}" is larger than ${MAX_EVIDENCE_MB} MB. Choose a smaller file.`,
        );
        return;
      }
      setError('');
      setAttachments((current) => [...current, ...picked]);
    } finally {
      endNativeActivity();
    }
  };

  const goNext = () => {
    setError('');
    if (selected.length === 0) {
      setError('Choose at least one topic for your report.');
      return;
    }
    setStep(2);
  };

  const submit = async () => {
    setError('');
    if (title.trim().length < 5) {
      setError('Give your report a short title (at least 5 characters).');
      return;
    }
    if (description.trim().length < 10) {
      setError('Please describe the concern in a little more detail.');
      return;
    }

    const form = new FormData();
    form.append('report_type', reportType);
    selected.forEach((tag) => form.append('categories', String(tag.id)));
    form.append('staff_involved', staffInvolved ? 'true' : 'false');
    form.append('title', title.trim());
    form.append('description', description.trim());
    if (related) form.append('related_report', String(related.id));

    let uploads = [];
    try {
      // Android can return a content:// address that the uploader cannot read.
      // Every file is copied to the app cache first, which gives it a path the
      // uploader can always open.
      for (const asset of attachments) {
        uploads.push(await prepareUpload(asset));
      }
      uploads.forEach(({ part }) => form.append('attachments', part));
    } catch (problem) {
      uploads.forEach(({ cleanup }) => cleanup());
      uploads = [];
      setError(problem.message);
      return;
    }

    setBusy(true);
    const result = await api('/api/reports/', { method: 'POST', body: form });
    setBusy(false);
    uploads.forEach(({ cleanup }) => cleanup());

    if (result.ok) {
      // My Reports is cached between tab switches; tell it this one is new.
      markReportsDirty();
      setDone(result.data);
      return;
    }
    setError(errorMessage(result.data, 'Could not submit the report. Please try again.'));
  };

  const viewSubmitted = () => {
    const submitted = done;
    setDone(null);
    if (submitted) router.replace(`/reports/${submitted.id}`);
  };

  const backToReports = () => {
    setDone(null);
    router.replace('/(tabs)/my-reports');
  };

  return (
    <ScreenBackground variant="compact">
      <TopBar
        title={step === 1 ? 'Submit a Concern' : 'Report Details'}
        onBack={() => (step === 1 ? router.back() : setStep(1))}
      />

      <ScrollView
        ref={scrollRef}
        contentContainerStyle={styles.content}
        keyboardShouldPersistTaps="handled"
        keyboardDismissMode="on-drag"
        showsVerticalScrollIndicator={false}
      >
        {step === 1 ? (
          <>
            <Text style={styles.helper}>Choose how you want to submit this report:</Text>

            <ErrorBanner message={error} />

            {TYPES.filter(
              (type) => !related || related.report_type !== 'confidential' || type.key === 'confidential',
            ).map((type) => {
              const active = reportType === type.key;
              return (
                <Pressable
                  key={type.key}
                  onPress={() => setReportType(type.key)}
                  accessibilityRole="radio"
                  accessibilityState={{ checked: active }}
                  style={[styles.typeCard, active ? styles.typeCardActive : styles.typeCardIdle]}
                >
                  <View style={styles.typeIcon}>
                    <Ionicons name={type.icon} size={20} color={colors.brand700} />
                  </View>
                  <View style={{ flex: 1 }}>
                    <Text style={styles.typeTitle}>{type.title}</Text>
                    <Text style={styles.typeDescription}>{type.description}</Text>
                  </View>
                  <View style={styles.typeCheck}>
                    <Ionicons
                      name={active ? 'checkmark' : 'ellipse-outline'}
                      size={20}
                      color={colors.brand700}
                    />
                  </View>
                </Pressable>
              );
            })}
            {related && related.report_type === 'confidential' ? (
              <View style={styles.noticeCard}>
                <Ionicons name="shield-lock-outline" size={16} color={colors.brand700} />
                <Text style={styles.noticeText}>
                  This follows up a confidential report, so it must also be confidential.
                </Text>
              </View>
            ) : null}

            <Text style={styles.sectionLabel}>What is this about?</Text>
            <Text style={styles.sectionHelper}>
              Pick everything that applies. Your report goes to every office that handles
              those topics.
            </Text>

            {categories.length === 0 ? (
              <ActivityIndicator color={colors.brand700} style={{ marginVertical: 16 }} />
            ) : (
              <View style={styles.tagWrap}>
                {categories.map((tag) => {
                  const active = selected.some((entry) => entry.id === tag.id);
                  return (
                    <Pressable
                      key={tag.id}
                      onPress={() => toggleTag(tag)}
                      accessibilityRole="checkbox"
                      accessibilityState={{ checked: active }}
                      style={[styles.tag, active ? styles.tagActive : styles.tagIdle]}
                    >
                      <Ionicons
                        name={active ? 'checkmark-circle' : 'ellipse-outline'}
                        size={16}
                        color={active ? colors.white : colors.brand700}
                      />
                      <Text style={[styles.tagText, active && styles.tagTextActive]}>
                        {tag.name}
                      </Text>
                    </Pressable>
                  );
                })}
              </View>
            )}

            {staffInvolved ? (
              <View style={styles.noticeCard}>
                <Ionicons name="shield-checkmark-outline" size={16} color={colors.brand700} />
                <Text style={styles.noticeText}>
                  Because a teacher or school personnel is involved, the Dean&apos;s Office
                  handles this report. You do not have to name anyone.
                </Text>
              </View>
            ) : null}

            <Pressable
              onPress={() => setPickerOpen(true)}
              style={styles.followCard}
              accessibilityRole="button"
            >
              <View style={styles.typeIcon}>
                <Ionicons name="git-merge-outline" size={20} color={colors.brand700} />
              </View>
              <View style={{ flex: 1 }}>
                <Text style={styles.typeTitle}>
                  {related ? `Follow-up of ${related.reference}` : 'Related to an earlier report?'}
                </Text>
                <Text style={styles.typeDescription} numberOfLines={2}>
                  {related
                    ? related.title
                    : 'Optional. Link this report to a concern you already submitted.'}
                </Text>
              </View>
              {related ? (
                <Pressable
                  onPress={() => setRelated(null)}
                  hitSlop={10}
                  accessibilityLabel="Remove the linked report"
                >
                  <Ionicons name="close-circle" size={20} color={colors.brand700} />
                </Pressable>
              ) : (
                <Ionicons name="chevron-forward" size={18} color={colors.brand600} />
              )}
            </Pressable>

            <View style={styles.spacer} />
            <PrimaryButton label="Next" onPress={goNext} />
          </>
        ) : (
          <>
            <Text style={styles.helper}>Describe your concern…</Text>

            <ErrorBanner message={error} />

            {related ? (
              <View style={styles.followBanner}>
                <Ionicons name="git-merge-outline" size={15} color={colors.brand700} />
                <Text style={styles.followBannerText}>
                  Follow-up of {related.reference} · {related.title}
                </Text>
              </View>
            ) : null}

            <View style={styles.summaryRow}>
              {selected.map((tag) => (
                <View key={tag.id} style={styles.summaryTag}>
                  <Text style={styles.summaryTagText}>{tag.name}</Text>
                </View>
              ))}
            </View>

            <Text style={styles.fieldLabel}>Report title</Text>
            <TextInput
              style={styles.titleInput}
              placeholder="e.g. Bullying in my section"
              accessibilityLabel="Report title"
              placeholderTextColor={colors.textMuted}
              value={title}
              onChangeText={setTitle}
              maxLength={160}
              returnKeyType="next"
            />

            <Text style={styles.fieldLabel}>Description</Text>
            <View style={styles.textareaWrap}>
              <TextInput
                style={styles.textarea}
                placeholder="Be as detailed as you can."
                accessibilityLabel="Description"
                placeholderTextColor={colors.textMuted}
                value={description}
                onChangeText={setDescription}
                multiline
                maxLength={5000}
                textAlignVertical="top"
              />
              <Text style={styles.counter}>{description.length}/5000</Text>
            </View>

            <Text style={styles.sectionLabel}>Attach Evidence (Optional)</Text>
            <Text style={styles.sectionHelper}>
              Photos, videos and audio, up to {MAX_EVIDENCE_MB} MB each. You can
              add more than one of each.
            </Text>
            <View style={styles.attachRow}>
              {[
                { key: 'image', icon: 'image-outline', label: 'Image' },
                { key: 'video', icon: 'videocam-outline', label: 'Video' },
                { key: 'audio', icon: 'mic-outline', label: 'Audio' },
              ].map((item) => (
                <Pressable
                  key={item.key}
                  style={[styles.attachCard, audioOpen && item.key === 'audio' && styles.attachCardActive]}
                  onPress={() => pick(item.key)}
                  accessibilityRole="button"
                  accessibilityLabel={`Attach ${item.label.toLowerCase()}`}
                >
                  <Ionicons name={item.icon} size={22} color={colors.brand700} />
                  <Text style={styles.attachLabel}>{item.label}</Text>
                </Pressable>
              ))}
            </View>

            {audioOpen ? (
              <View style={{ marginTop: spacing.md }}>
                {/* Audio keeps its own playback row, which is the only place an
                    audio file is listed. Before, the same file also appeared in
                    the generic attachment list with a second delete control. */}
                <AudioRecorder
                  values={attachments.filter((asset) => asset.kind === 'audio')}
                  onAdd={(asset) => {
                    if (attachments.length >= MAX_ATTACHMENTS) {
                      setError(`A report can carry at most ${MAX_ATTACHMENTS} files.`);
                      return;
                    }
                    setError('');
                    // The picker can add several files in one tick, when the
                    // render-time count above is already stale. Cap again
                    // against the latest list so the limit still holds.
                    setAttachments((current) =>
                      current.length >= MAX_ATTACHMENTS ? current : [...current, asset],
                    );
                  }}
                  onRemove={(asset) =>
                    setAttachments((current) => current.filter((entry) => entry !== asset))
                  }
                  onError={(message) => setError(message)}
                />
              </View>
            ) : null}

            {attachments.some((asset) => asset.kind !== 'audio') ? (
              <View style={styles.attachedList}>
                {attachments
                  .filter((asset) => asset.kind !== 'audio')
                  .map((asset, index) => (
                    <View key={`${asset.uri}-${index}`} style={styles.mediaCard}>
                      {asset.kind === 'image' ? (
                        <Pressable
                          onPress={() => setFullImage(asset)}
                          style={styles.mediaPreview}
                          accessibilityRole="button"
                          accessibilityLabel={`Open ${asset.name} in full`}
                        >
                          <Image
                            source={{ uri: asset.uri }}
                            style={styles.mediaPreview}
                            resizeMode="contain"
                            accessibilityLabel={`Preview of ${asset.name}`}
                          />
                        </Pressable>
                      ) : (
                        <VideoPlayer
                          source={asset.uri}
                          style={styles.mediaPreview}
                          accessibilityLabel="Video evidence preview"
                        />
                      )}
                      <View style={styles.mediaMeta}>
                        <Ionicons
                          name={KIND_ICON[asset.kind] || 'document-attach-outline'}
                          size={16}
                          color={colors.brand700}
                        />
                        <Text style={styles.attachedName} numberOfLines={1}>
                          {asset.name}
                        </Text>
                        <Pressable
                          onPress={() =>
                            setAttachments((current) =>
                              current.filter((entry) => entry !== asset),
                            )
                          }
                          hitSlop={8}
                          accessibilityRole="button"
                          accessibilityLabel={`Remove ${asset.name}`}
                        >
                          <Ionicons name="trash-outline" size={18} color={colors.danger} />
                        </Pressable>
                      </View>
                    </View>
                  ))}
              </View>
            ) : null}

            {reportType === 'anonymous' ? (
              <View style={styles.noticeCard}>
                <Ionicons name="shield-checkmark-outline" size={16} color={colors.brand700} />
                <Text style={styles.noticeText}>
                  This report is anonymous. Photos you attach have their hidden metadata
                  removed before they are stored, and staff have no way to trace the report
                  back to you.
                </Text>
              </View>
            ) : null}

            <View style={styles.reminderRow}>
              <Ionicons name="information-circle-outline" size={15} color={colors.brand700} />
              <Text style={styles.reminderText}>
                Take a moment to review your title and description. You can follow up with staff
                from My Reports after submitting.
              </Text>
            </View>

            <View style={styles.spacer} />
            <PrimaryButton label="Submit Report" onPress={submit} loading={busy} />
          </>
        )}
      </ScrollView>

      {/* Pick the earlier report this one continues. Optional at every step. */}
      <AppDialog
        visible={pickerOpen}
        icon="git-merge-outline"
        title="Link an earlier report"
        message="Choose the report this concern follows up on. This is optional."
        confirmLabel="Done"
        onConfirm={() => setPickerOpen(false)}
        onCancel={() => setPickerOpen(false)}
      >
        <ScrollView style={styles.pickerList} showsVerticalScrollIndicator={false}>
          <Pressable
            onPress={() => {
              setRelated(null);
              setPickerOpen(false);
            }}
            style={[styles.pickerRow, !related && styles.pickerRowActive]}
            accessibilityRole="button"
          >
            <Ionicons
              name={!related ? 'radio-button-on' : 'radio-button-off'}
              size={18}
              color={colors.brand700}
            />
            <Text style={styles.pickerTitle}>No — this is a new concern</Text>
          </Pressable>

          {previous.length === 0 ? (
            <Text style={styles.pickerEmpty}>
              You have no earlier reports to link to.
            </Text>
          ) : (
            previous.slice(0, 6).map((entry) => {
              const active = related?.id === entry.id;
              return (
                <Pressable
                  key={entry.id}
                  onPress={() => {
                    setRelated(entry);
                    // A follow-up of a confidential report must also be
                    // confidential; the backend rejects it otherwise.
                    if (entry.report_type === 'confidential') {
                      setReportType('confidential');
                    }
                    setPickerOpen(false);
                  }}
                  style={[styles.pickerRow, styles.pickerRowStack, active && styles.pickerRowActive]}
                  accessibilityRole="button"
                >
                  <Ionicons
                    name={active ? 'radio-button-on' : 'radio-button-off'}
                    size={18}
                    color={colors.brand700}
                  />
                  <View style={{ flex: 1 }}>
                    <Text style={styles.pickerTitle}>
                      {entry.reference} · {entry.title}
                    </Text>
                    <View style={styles.pickerMeta}>
                      <StatusPill status={entry.status} label={entry.status_label} compact />
                      <Text style={styles.pickerDate}>{formatDate(entry.created_at)}</Text>
                    </View>
                  </View>
                </Pressable>
              );
            })
          )}
        </ScrollView>
      </AppDialog>

      <AppDialog
        visible={Boolean(done)}
        icon="checkmark-circle"
        title="Report submitted"
        message={
          done
            ? `Your report ${done.reference} was submitted.\n\nOpen it now to follow its progress, or find it any time in My Reports.`
            : ''
        }
        confirmLabel="View my report"
        cancelLabel="My Reports"
        onConfirm={viewSubmitted}
        onCancel={backToReports}
      />

      {fullImage ? (
        <Modal
          visible
          transparent
          animationType="fade"
          onRequestClose={() => setFullImage(null)}
          style={styles.modal}
        >
          <Pressable style={styles.modalOverlay} onPress={() => setFullImage(null)}>
            <Ionicons name="close" size={24} color={colors.white} style={styles.modalClose} />
            <View style={styles.modalContent}>
              <Image
                source={{ uri: fullImage.uri }}
                style={styles.modalImage}
                resizeMode="contain"
                accessibilityLabel="Evidence image at full size"
              />
            </View>
          </Pressable>
        </Modal>
      ) : null}
    </ScreenBackground>
  );
}

const styles = StyleSheet.create({
  modal: { backgroundColor: 'rgba(0,0,0,0.85)' },
  modalOverlay: { flex: 1 },
  modalClose: { position: 'absolute', top: spacing.xl, right: spacing.xl },
  modalContent: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: spacing.lg,
  },
  modalImage: { width: '100%', height: '100%' },
  content: { paddingHorizontal: spacing.xl, paddingBottom: spacing.xxxl },
  helper: {
    fontSize: 15,
    fontFamily: fonts.regular,
    color: colors.textSecondary,
    marginBottom: spacing.lg,
    lineHeight: 21,
  },
  typeCard: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    borderRadius: radii.card,
    padding: spacing.lg,
    marginBottom: spacing.md,
    // The selected card draws a border; keeping the same width on the idle
    // card means the icon and the text do not jump sideways when it is picked.
    borderWidth: 1.5,
    borderColor: 'transparent',
  },
  typeCardActive: {
    backgroundColor: 'rgba(255,255,255,0.28)',
    borderColor: colors.brand700,
  },
  typeCardIdle: { backgroundColor: colors.surfaceLight },
  typeIcon: {
    width: 40,
    height: 40,
    borderRadius: 20,
    backgroundColor: 'rgba(92,53,152,0.12)',
    alignItems: 'center',
    justifyContent: 'center',
  },
  // A fixed box for the selected/unselected glyph: the check mark and the
  // empty circle have different shapes, and without this the row's text
  // nudges sideways the moment the card is picked.
  typeCheck: {
    width: 22,
    height: 22,
    alignItems: 'center',
    justifyContent: 'center',
  },
  typeTitle: { fontSize: 15, fontFamily: fonts.semi, color: colors.textPrimary },
  typeDescription: {
    marginTop: 2,
    fontSize: 12,
    fontFamily: fonts.regular,
    color: colors.textSecondary,
    lineHeight: 17,
  },
  sectionLabel: {
    marginTop: spacing.lg,
    marginBottom: spacing.sm,
    fontSize: 13,
    fontFamily: fonts.semi,
    color: colors.textPrimary,
    letterSpacing: 0.2,
  },
  sectionHelper: {
    marginTop: -spacing.xs,
    marginBottom: spacing.md,
    fontSize: 12,
    fontFamily: fonts.regular,
    color: colors.textMuted,
    lineHeight: 17,
  },
  tagWrap: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
  tag: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    paddingHorizontal: 12,
    paddingVertical: 9,
    borderRadius: radii.pill,
    borderWidth: 1,
  },
  tagActive: { backgroundColor: colors.brand700, borderColor: colors.brand700 },
  tagIdle: {
    backgroundColor: 'rgba(255,255,255,0.55)',
    borderColor: colors.lav400,
  },
  tagText: { fontSize: 12.5, fontFamily: fonts.medium, color: colors.textSecondary },
  tagTextActive: { color: colors.white },
  followCard: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    marginTop: spacing.lg,
    padding: spacing.lg,
    borderRadius: radii.card,
    // Opaque: an elevated Android view with a translucent background drew a
    // pale rectangle behind the rounded corners.
    backgroundColor: colors.surfaceRaised,
    borderWidth: 1,
    borderColor: colors.lav400,
    ...shadow.card,
  },
  summaryRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 6,
    marginBottom: spacing.md,
  },
  summaryTag: {
    paddingHorizontal: 10,
    paddingVertical: 5,
    borderRadius: radii.pill,
    backgroundColor: 'rgba(92,53,152,0.12)',
  },
  summaryTagText: { fontSize: 11.5, fontFamily: fonts.medium, color: colors.brand700 },
  followBanner: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    padding: spacing.md,
    borderRadius: radii.sm,
    backgroundColor: 'rgba(255,255,255,0.7)',
    borderWidth: 1,
    borderColor: colors.brand600,
    marginBottom: spacing.lg,
  },
  followBannerText: {
    flex: 1,
    fontSize: 12,
    fontFamily: fonts.medium,
    color: colors.brand700,
  },
  fieldLabel: {
    marginBottom: spacing.sm,
    fontSize: 13,
    fontFamily: fonts.semi,
    color: colors.textPrimary,
  },
  titleInput: {
    backgroundColor: 'rgba(255,255,255,0.85)',
    borderRadius: radii.input,
    borderWidth: 1,
    borderColor: colors.lav400,
    paddingHorizontal: spacing.lg,
    paddingVertical: spacing.md,
    fontSize: 15,
    fontFamily: fonts.regular,
    color: colors.textPrimary,
    marginBottom: spacing.lg,
  },
  textareaWrap: { marginBottom: spacing.lg },
  textarea: {
    minHeight: 140,
    backgroundColor: 'rgba(255,255,255,0.85)',
    borderRadius: radii.card,
    borderWidth: 1,
    borderColor: colors.lav400,
    padding: spacing.lg,
    paddingBottom: spacing.xxl,
    fontSize: 14.5,
    fontFamily: fonts.regular,
    color: colors.textPrimary,
    lineHeight: 21,
  },
  counter: {
    position: 'absolute',
    right: spacing.lg,
    bottom: spacing.sm,
    fontSize: 10.5,
    fontFamily: fonts.regular,
    color: colors.textMuted,
  },
  attachRow: { flexDirection: 'row', gap: spacing.sm },
  attachCard: {
    flex: 1,
    alignItems: 'center',
    gap: 6,
    paddingVertical: spacing.lg,
    borderRadius: radii.card,
    backgroundColor: 'rgba(255,255,255,0.6)',
    borderWidth: 1,
    borderColor: colors.lav400,
  },
  attachCardActive: { borderColor: colors.brand700, backgroundColor: 'rgba(255,255,255,0.85)' },
  attachLabel: { fontSize: 11.5, fontFamily: fonts.medium, color: colors.textSecondary },
  attachedList: { marginTop: spacing.md, gap: spacing.md },
  mediaCard: {
    borderRadius: radii.sm,
    overflow: 'hidden',
    backgroundColor: colors.surfaceRaised,
    borderWidth: 1,
    borderColor: colors.lav400,
  },
  mediaPreview: {
    width: '100%',
    height: 180,
    backgroundColor: colors.lav100,
  },
  mediaMeta: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.sm,
  },
  attachedName: {
    flex: 1,
    fontSize: 12.5,
    fontFamily: fonts.regular,
    color: colors.textPrimary,
  },
  noticeCard: {
    flexDirection: 'row',
    gap: spacing.sm,
    marginTop: spacing.lg,
    padding: spacing.md,
    borderRadius: radii.sm,
    backgroundColor: 'rgba(255,255,255,0.55)',
    borderWidth: 1,
    borderColor: colors.lav400,
  },
  noticeText: {
    flex: 1,
    fontSize: 11.5,
    fontFamily: fonts.regular,
    color: colors.textSecondary,
    lineHeight: 16,
  },
  reminderRow: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: 8,
    marginTop: spacing.lg,
  },
  reminderText: {
    flex: 1,
    fontSize: 11.5,
    fontFamily: fonts.regular,
    color: colors.textMuted,
    lineHeight: 16,
  },
  pickerList: { gap: spacing.xs, marginTop: spacing.sm, maxHeight: 320 },
  pickerRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
    paddingVertical: 10,
    paddingHorizontal: spacing.sm,
    borderRadius: radii.sm,
  },
  pickerRowStack: { alignItems: 'flex-start' },
  pickerRowActive: { backgroundColor: 'rgba(92,53,152,0.1)' },
  pickerTitle: { flex: 1, fontSize: 13, fontFamily: fonts.medium, color: colors.textPrimary },
  pickerMeta: { flexDirection: 'row', alignItems: 'center', gap: 8, marginTop: 4 },
  pickerDate: { fontSize: 11, fontFamily: fonts.regular, color: colors.textMuted },
  pickerEmpty: {
    fontSize: 12.5,
    fontFamily: fonts.regular,
    color: colors.textSecondary,
    paddingVertical: spacing.sm,
  },
  spacer: { height: spacing.xl },
});
