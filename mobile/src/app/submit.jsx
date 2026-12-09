import { Ionicons } from '@expo/vector-icons';
import * as ImagePicker from 'expo-image-picker';
import { useRouter } from 'expo-router';
import { useEffect, useState } from 'react';
import {
  ActivityIndicator,
  Alert,
  ScrollView,
  StyleSheet,
  Switch,
  Text,
  TextInput,
  View,
  Pressable,
} from 'react-native';

import { ErrorBanner, PrimaryButton, ScreenBackground, TopBar } from '../components/ui';
import { api, errorMessage } from '../lib/api';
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

/**
 * Submit a concern.
 *
 * Two steps: what the report is (type, tags, whether staff are involved) and
 * then the details. The tags are the routing: the backend takes the offices
 * those tags belong to and sends the report there. Nothing here decides which
 * office sees it, and the student never picks a person.
 */
export default function SubmitConcernScreen() {
  const router = useRouter();
  const [step, setStep] = useState(1);
  const [reportType, setReportType] = useState('confidential');
  const [categories, setCategories] = useState([]);
  const [selected, setSelected] = useState([]);
  const [staffInvolved, setStaffInvolved] = useState(false);
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [attachments, setAttachments] = useState([]);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    (async () => {
      const result = await api('/api/reports/categories/');
      if (result.ok) setCategories(result.data);
    })();
  }, []);

  const toggleTag = (tag) =>
    setSelected((current) =>
      current.some((entry) => entry.id === tag.id)
        ? current.filter((entry) => entry.id !== tag.id)
        : [...current, tag],
    );

  const pick = async (kind) => {
    if (kind === 'audio') {
      Alert.alert(
        'Audio evidence',
        'Audio recording will be added in a later build. You can attach images or video today.',
      );
      return;
    }
    const permission = await ImagePicker.requestMediaLibraryPermissionsAsync();
    if (!permission.granted) {
      Alert.alert('Permission needed', 'Allow photo access to attach evidence.');
      return;
    }
    const result = await ImagePicker.launchImageLibraryAsync({
      mediaTypes: kind === 'image' ? ['images'] : ['videos'],
      quality: 0.7,
    });
    if (!result.canceled && result.assets?.length) {
      const asset = result.assets[0];
      setAttachments((current) => [
        ...current,
        {
          uri: asset.uri,
          name: asset.fileName || `${kind}-${Date.now()}`,
          type: asset.mimeType || (kind === 'image' ? 'image/jpeg' : 'video/mp4'),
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

    setBusy(true);
    const form = new FormData();
    form.append('report_type', reportType);
    selected.forEach((tag) => form.append('categories', String(tag.id)));
    form.append('staff_involved', staffInvolved ? 'true' : 'false');
    form.append('title', title.trim());
    form.append('description', description.trim());
    attachments.forEach((asset) => {
      form.append('attachments', { uri: asset.uri, name: asset.name, type: asset.type });
    });

    const result = await api('/api/reports/', { method: 'POST', body: form });
    setBusy(false);

    if (result.ok) {
      Alert.alert(
        'Report submitted',
        `Your report ${result.data.reference} was submitted.\n\n` +
          'You can follow its progress, and reply, in My Reports.',
      );
      router.replace('/(tabs)/my-reports');
      return;
    }
    setError(errorMessage(result.data, 'Could not submit the report. Please try again.'));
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

            <View style={styles.staffCard}>
              <View style={{ flex: 1 }}>
                <Text style={styles.staffTitle}>Is there staff involved?</Text>
                <Text style={styles.staffNote}>
                  Turn this on if a teacher or any school personnel is part of the concern.
                  The Dean&apos;s Office then handles your report. You do not have to name
                  anyone.
                </Text>
              </View>
              <Switch
                value={staffInvolved}
                onValueChange={setStaffInvolved}
                trackColor={{ false: colors.lav400, true: colors.brand600 }}
                thumbColor={colors.white}
                accessibilityLabel="Is there staff involved?"
              />
            </View>

            <View style={styles.spacer} />
            <PrimaryButton label="Next" onPress={goNext} />
          </>
        ) : (
          <>
            <Text style={styles.helper}>Describe your concern…</Text>

            <ErrorBanner message={error} />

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
                <Pressable key={item.key} style={styles.attachCard} onPress={() => pick(item.key)}>
                  <Ionicons name={item.icon} size={22} color={colors.brand700} />
                  <Text style={styles.attachLabel}>{item.label}</Text>
                </Pressable>
              ))}
            </View>

            {attachments.length > 0 ? (
              <View style={styles.attachedList}>
                {attachments.map((asset, index) => (
                  <View key={`${asset.uri}-${index}`} style={styles.attachedRow}>
                    <Ionicons
                      name={asset.kind === 'image' ? 'image-outline' : 'videocam-outline'}
                      size={16}
                      color={colors.brand700}
                    />
                    <Text style={styles.attachedName} numberOfLines={1}>
                      {asset.name}
                    </Text>
                    <Pressable
                      onPress={() =>
                        setAttachments((current) => current.filter((_, i) => i !== index))
                      }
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

            <View style={styles.spacer} />
            <PrimaryButton label="Submit Report" onPress={submit} loading={busy} />
          </>
        )}
      </ScrollView>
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
  staffCard: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    marginTop: spacing.xl,
    padding: spacing.lg,
    borderRadius: radii.card,
    backgroundColor: 'rgba(255,255,255,0.6)',
    borderWidth: 1,
    borderColor: colors.lav400,
    ...shadow.card,
  },
  staffTitle: { fontSize: 14.5, fontFamily: fonts.semi, color: colors.textPrimary },
  staffNote: {
    marginTop: 4,
    fontSize: 11.5,
    fontFamily: fonts.regular,
    color: colors.textSecondary,
    lineHeight: 16,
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
  spacer: { height: spacing.xl },
});
