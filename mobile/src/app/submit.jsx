import { Ionicons } from '@expo/vector-icons';
import * as ImagePicker from 'expo-image-picker';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { useEffect, useState } from 'react';
import {
  ActivityIndicator,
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
import { api, errorMessage } from '../lib/api';
import { prepareUpload } from '../lib/evidence';
import { formatDate } from '../lib/format';
import { colors, fonts, radii, shadow, spacing } from '../theme/tokens';

const TYPES = [
  {
    key: 'confidential',
    icon: 'lock-closed-outline',
    title: 'Confidential',
    description:
      'Your name is shared with the office that handles your report, so they can reach you.',
  },
  {
    key: 'anonymous',
    icon: 'happy-outline',
    title: 'Anonymous',
    description:
      'Nobody can see your name, your Account ID or your Student ID — not the office, not an administrator.',
  },
];

// The one tag that means "a teacher or a staff member is involved". It already
// routes the report to the Dean's Office, so asking a separate yes/no question
// asked the student the same thing twice.
const PERSONNEL_SLUG = 'personnel-concerns';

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
  const [reportType, setReportType] = useState('confidential');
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

  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(null);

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
            setStep(2);
          }
        }
      }
    })();
    // `params.related` only matters on the first load.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const staffInvolved = selected.some((tag) => tag.slug === PERSONNEL_SLUG);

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
    const permission = await ImagePicker.requestMediaLibraryPermissionsAsync();
    if (!permission.granted) {
      setError('Photo access is needed to attach evidence. Allow it in your phone settings.');
      return;
    }
    const result = await ImagePicker.launchImageLibraryAsync({
      mediaTypes: kind === 'image' ? ['images'] : ['videos'],
      quality: 0.7,
      videoMaxDuration: 120,
    });
    if (!result.canceled && result.assets?.length) {
      const asset = result.assets[0];
      setError('');
      setAttachments((current) => [
        ...current,
        {
          uri: asset.uri,
          name: asset.fileName || `${kind}-${Date.now()}`,
          type: asset.mimeType || (kind === 'image' ? 'image/jpeg' : 'video/mp4'),
          size: asset.fileSize,
          kind,
        },
      ]);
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
      setDone(result.data);
      return;
    }
    setError(errorMessage(result.data, 'Could not submit the report. Please try again.'));
  };

  const closeDone = () => {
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
        contentContainerStyle={styles.content}
        keyboardShouldPersistTaps="handled"
        keyboardDismissMode="on-drag"
        showsVerticalScrollIndicator={false}
      >
        {step === 1 ? (
          <>
            <Text style={styles.helper}>Choose how you want to submit this report:</Text>

            <ErrorBanner message={error} />

            {TYPES.map((type) => {
              const active = reportType === type.key;
              return (
                <Pressable
                  key={type.key}
                  onPress={() => setReportType(type.key)}
                  accessibilityRole="radio"
                  accessibilityState={{ selected: active }}
                  style={[styles.typeCard, active ? styles.typeCardActive : styles.typeCardIdle]}
                >
                  <View style={styles.typeIcon}>
                    <Ionicons name={type.icon} size={20} color={colors.brand700} />
                  </View>
                  <View style={{ flex: 1 }}>
                    <Text style={styles.typeTitle}>{type.title}</Text>
                    <Text style={styles.typeDescription}>{type.description}</Text>
                  </View>
                  <Ionicons
                    name={active ? 'checkmark' : 'ellipse-outline'}
                    size={20}
                    color={colors.brand700}
                  />
                </Pressable>
              );
            })}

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
              {staffInvolved ? (
                <View style={[styles.summaryTag, styles.summaryTagStaff]}>
                  <Text style={styles.summaryTagText}>Staff involved</Text>
                </View>
              ) : null}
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
                <AudioRecorder
                  value={attachments.find((asset) => asset.kind === 'audio')}
                  onChange={(asset) => {
                    setError('');
                    setAttachments((current) => {
                      const others = current.filter((entry) => entry.kind !== 'audio');
                      return asset ? [...others, asset] : others;
                    });
                  }}
                  onError={(message) => setError(message)}
                />
              </View>
            ) : null}

            {attachments.length > 0 ? (
              <View style={styles.attachedList}>
                {attachments.map((asset, index) => (
                  <View key={`${asset.uri}-${index}`} style={styles.attachedRow}>
                    <Ionicons
                      name={KIND_ICON[asset.kind] || 'document-attach-outline'}
                      size={16}
                      color={colors.brand700}
                    />
                    <Text style={styles.attachedName} numberOfLines={1}>
                      {asset.name}
                    </Text>
                    <Pressable
                      onPress={() => {
                        setAttachments((current) => current.filter((_, i) => i !== index));
                        if (asset.kind === 'audio') setAudioOpen(false);
                      }}
                      accessibilityLabel={`Remove ${asset.name}`}
                    >
                      <Ionicons name="close-circle-outline" size={18} color={colors.danger} />
                    </Pressable>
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
            ? `Your report ${done.reference} was submitted.\n\nYou can follow its progress, and reply, in My Reports.`
            : ''
        }
        confirmLabel="Go to My Reports"
        onConfirm={closeDone}
        onCancel={closeDone}
      />
    </ScreenBackground>
  );
}

const styles = StyleSheet.create({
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
  },
  typeCardActive: {
    backgroundColor: 'rgba(255,255,255,0.28)',
    borderWidth: 1.5,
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
    backgroundColor: 'rgba(255,255,255,0.6)',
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
  summaryTagStaff: { backgroundColor: 'rgba(92,53,152,0.22)' },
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
  attachedList: { marginTop: spacing.md, gap: spacing.sm },
  attachedRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.sm,
    borderRadius: radii.sm,
    backgroundColor: 'rgba(255,255,255,0.7)',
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
