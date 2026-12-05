import { Ionicons } from '@expo/vector-icons';
import * as ImagePicker from 'expo-image-picker';
import { useRouter } from 'expo-router';
import { useEffect, useState } from 'react';
import {
  ActivityIndicator,
  Alert,
  Modal,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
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
      'Your identity is visible only to authorized staff, including safeguarding staff.',
  },
  {
    key: 'anonymous',
    icon: 'happy-outline',
    title: 'Anonymous',
    description:
      'Your identity stays hidden from staff, except in a logged safeguarding review approved by two staff members.',
  },
];

export default function SubmitConcernScreen() {
  const router = useRouter();
  const [step, setStep] = useState(1);
  const [reportType, setReportType] = useState('confidential');
  const [categories, setCategories] = useState([]);
  const [category, setCategory] = useState(null);
  const [pickerOpen, setPickerOpen] = useState(false);
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [attachments, setAttachments] = useState([]);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  // Personnel the student names as involved in the concern. These accounts are
  // excluded from the report by the backend, even if they are administrators.
  const [personnel, setPersonnel] = useState([]);
  const [personnelOpen, setPersonnelOpen] = useState(false);
  const [personnelSearch, setPersonnelSearch] = useState('');
  const [personnelLoading, setPersonnelLoading] = useState(false);
  const [selectedPeople, setSelectedPeople] = useState([]);

  useEffect(() => {
    (async () => {
      const result = await api('/api/reports/categories/');
      if (result.ok) setCategories(result.data);
    })();
  }, []);

  // Loaded once when the picker is first opened. The server only ever returns
  // active personnel, so a disabled account cannot be picked.
  const loadPersonnel = async (term = '') => {
    setPersonnelLoading(true);
    const query = term.trim() ? `?search=${encodeURIComponent(term.trim())}` : '';
    const result = await api(`/api/reports/personnel/${query}`);
    setPersonnelLoading(false);
    if (result.ok) setPersonnel(result.data);
  };

  const openPersonnel = () => {
    setPersonnelOpen(true);
    loadPersonnel('');
  };

  const togglePerson = (person) => {
    setSelectedPeople((current) =>
      current.some((entry) => entry.id === person.id)
        ? current.filter((entry) => entry.id !== person.id)
        : [...current, person],
    );
  };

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
    if (!category) {
      setError('Choose a category for your report.');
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
    form.append('category', String(category.id));
    form.append('title', title.trim());
    form.append('description', description.trim());
    selectedPeople.forEach((person) => {
      form.append('involved_staff', String(person.id));
    });
    attachments.forEach((asset) => {
      form.append('attachments', { uri: asset.uri, name: asset.name, type: asset.type });
    });

    const result = await api('/api/reports/', { method: 'POST', body: form });
    setBusy(false);

    if (result.ok) {
      const secret = result.data.secret_code;
      Alert.alert(
        'Report submitted',
        `Your report ${result.data.reference} was submitted.\n\n` +
          (secret
            ? `Reference: ${result.data.reference}\nSecret code: ${secret}\n\nKeep this secret code. It is shown only once and, together with the reference, lets you check this report without signing in.`
            : 'You can follow its progress in My Reports.'),
      );
      router.replace('/(tabs)/my-reports');
      return;
    }
    setError(errorMessage(result.data, 'Could not submit the report. Please try again.'));
  };

  return (
    <ScreenBackground variant="app2">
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
            <Text style={styles.helper}>
              Choose how you want to submit this report:
            </Text>

            <ErrorBanner message={error} />

            {TYPES.map((type) => {
              const active = reportType === type.key;
              return (
                <Pressable
                  key={type.key}
                  onPress={() => setReportType(type.key)}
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

            <Text style={styles.sectionLabel}>Category</Text>
            <Pressable style={styles.select} onPress={() => setPickerOpen(true)}>
              <Text style={[styles.selectText, !category && styles.selectPlaceholder]}>
                {category ? category.name : 'Select a category'}
              </Text>
              <Ionicons name="chevron-down" size={18} color={colors.brand700} />
            </Pressable>

            <View style={styles.spacer} />
            <PrimaryButton label="Next" onPress={goNext} />
          </>
        ) : (
          <>
            <Text style={styles.helper}>Describe your concern…</Text>

            <ErrorBanner message={error} />

            <TextInput
              style={styles.titleInput}
              placeholder="Report title"
              placeholderTextColor={colors.textMuted}
              value={title}
              onChangeText={setTitle}
              maxLength={160}
            />

            <View style={styles.textareaWrap}>
              <TextInput
                style={styles.textarea}
                placeholder="Be as detailed as you can."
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
                    >
                      <Ionicons name="close-circle-outline" size={18} color={colors.danger} />
                    </Pressable>
                  </View>
                ))}
              </View>
            ) : null}

            <Text style={styles.sectionLabel}>People Involved in This Concern</Text>
            <View style={styles.noticeCard}>
              <Ionicons name="lock-closed-outline" size={16} color={colors.brand700} />
              <Text style={styles.noticeText}>
                Personnel selected in this section will not be notified about this report
                and will not be allowed to view or access it. This restriction applies even
                if they have administrative or supervisory permissions.
              </Text>
            </View>
            <Text style={styles.noticeHelper}>
              Optional. Add anyone connected to this concern — a staff member, coordinator
              or administrator.
            </Text>

            {selectedPeople.length > 0 ? (
              <View style={styles.attachedList}>
                {selectedPeople.map((person) => (
                  <View key={person.id} style={styles.attachedRow}>
                    <Ionicons name="person-outline" size={16} color={colors.brand700} />
                    <View style={{ flex: 1 }}>
                      <Text style={styles.attachedName} numberOfLines={1}>
                        {person.full_name}
                      </Text>
                      <Text style={styles.selectedMeta} numberOfLines={1}>
                        {[person.role_label, person.department].filter(Boolean).join(' · ')}
                      </Text>
                    </View>
                    <Pressable
                      onPress={() =>
                        setSelectedPeople((current) =>
                          current.filter((entry) => entry.id !== person.id),
                        )
                      }
                      accessibilityLabel={`Remove ${person.full_name}`}
                    >
                      <Ionicons name="close-circle-outline" size={18} color={colors.danger} />
                    </Pressable>
                  </View>
                ))}
              </View>
            ) : null}

            <Pressable style={styles.addPerson} onPress={openPersonnel}>
              <Ionicons name="add-circle-outline" size={18} color={colors.brand700} />
              <Text style={styles.addPersonLabel}>
                {selectedPeople.length ? 'Add another person' : 'Select people'}
              </Text>
            </Pressable>

            <View style={styles.spacer} />
            <PrimaryButton label="Submit Report" onPress={submit} loading={busy} />
          </>
        )}
      </ScrollView>

      <Modal visible={personnelOpen} transparent animationType="fade">
        <Pressable style={styles.modalBackdrop} onPress={() => setPersonnelOpen(false)}>
          <View style={styles.modalCard}>
            <Text style={styles.modalTitle}>People involved</Text>
            <TextInput
              style={styles.searchInput}
              placeholder="Search by name or department"
              placeholderTextColor={colors.textMuted}
              value={personnelSearch}
              onChangeText={(value) => {
                setPersonnelSearch(value);
                loadPersonnel(value);
              }}
              autoCorrect={false}
            />
            {personnelLoading ? (
              <ActivityIndicator color={colors.brand700} />
            ) : personnel.length === 0 ? (
              <Text style={styles.modalEmpty}>No matching personnel found.</Text>
            ) : (
              <ScrollView style={{ maxHeight: 340 }} keyboardShouldPersistTaps="handled">
                {personnel.map((person) => {
                  const selected = selectedPeople.some((entry) => entry.id === person.id);
                  return (
                    <Pressable
                      key={person.id}
                      style={styles.modalItem}
                      onPress={() => togglePerson(person)}
                    >
                      <View style={{ flex: 1 }}>
                        <Text style={styles.modalItemText}>{person.full_name}</Text>
                        <Text style={styles.selectedMeta}>
                          {[person.role_label, person.department, person.position]
                            .filter(Boolean)
                            .join(' · ')}
                        </Text>
                      </View>
                      <Ionicons
                        name={selected ? 'checkmark-circle' : 'ellipse-outline'}
                        size={20}
                        color={colors.brand700}
                      />
                    </Pressable>
                  );
                })}
              </ScrollView>
            )}
            <PrimaryButton label="Done" onPress={() => setPersonnelOpen(false)} />
          </View>
        </Pressable>
      </Modal>

      <Modal visible={pickerOpen} transparent animationType="fade">
        <Pressable style={styles.modalBackdrop} onPress={() => setPickerOpen(false)}>
          <View style={styles.modalCard}>
            <Text style={styles.modalTitle}>Select a category</Text>
            {categories.length === 0 ? (
              <ActivityIndicator color={colors.brand700} />
            ) : (
              <ScrollView style={{ maxHeight: 340 }}>
                {categories.map((item) => (
                  <Pressable
                    key={item.id}
                    style={styles.modalItem}
                    onPress={() => {
                      setCategory(item);
                      setPickerOpen(false);
                    }}
                  >
                    <Text style={styles.modalItemText}>{item.name}</Text>
                    {category?.id === item.id ? (
                      <Ionicons name="checkmark" size={18} color={colors.brand700} />
                    ) : null}
                  </Pressable>
                ))}
              </ScrollView>
            )}
          </View>
        </Pressable>
      </Modal>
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
    fontSize: 15,
    fontFamily: fonts.semi,
    color: colors.textPrimary,
  },
  select: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    backgroundColor: colors.surfaceInput,
    borderRadius: radii.input,
    height: 54,
    paddingHorizontal: spacing.lg,
  },
  selectText: { fontSize: 15, fontFamily: fonts.regular, color: colors.textPrimary },
  selectPlaceholder: { color: colors.textMuted },
  spacer: { height: spacing.xxl },
  titleInput: {
    backgroundColor: colors.surfaceInput,
    borderRadius: radii.input,
    height: 54,
    paddingHorizontal: spacing.lg,
    fontSize: 15,
    fontFamily: fonts.regular,
    color: colors.textPrimary,
    marginBottom: spacing.md,
  },
  textareaWrap: {
    backgroundColor: 'rgba(255,255,255,0.55)',
    borderRadius: radii.card,
    padding: spacing.lg,
    minHeight: 190,
    ...shadow.card,
  },
  textarea: {
    flex: 1,
    minHeight: 140,
    fontSize: 15,
    fontFamily: fonts.regular,
    color: colors.textPrimary,
  },
  counter: {
    alignSelf: 'flex-end',
    fontSize: 12,
    fontFamily: fonts.regular,
    color: colors.textMuted,
  },
  attachRow: { flexDirection: 'row', gap: spacing.md },
  attachCard: {
    flex: 1,
    height: 86,
    borderRadius: radii.card,
    backgroundColor: colors.surface,
    alignItems: 'center',
    justifyContent: 'center',
    gap: 6,
  },
  attachLabel: { fontSize: 12, fontFamily: fonts.medium, color: colors.textSecondary },
  attachedList: { marginTop: spacing.md, gap: spacing.sm },
  attachedRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
    backgroundColor: 'rgba(255,255,255,0.5)',
    borderRadius: radii.sm,
    padding: spacing.md,
  },
  attachedName: { flex: 1, fontSize: 12, fontFamily: fonts.regular, color: colors.textSecondary },
  modalBackdrop: {
    flex: 1,
    backgroundColor: 'rgba(22,0,51,0.45)',
    justifyContent: 'center',
    padding: spacing.xl,
  },
  modalCard: {
    backgroundColor: colors.surface,
    borderRadius: radii.card,
    padding: spacing.xl,
    gap: spacing.md,
  },
  modalTitle: { fontSize: 17, fontFamily: fonts.bold, color: colors.textPrimary },
  modalItem: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingVertical: spacing.md,
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderBottomColor: colors.lav400,
  },
  modalItemText: { fontSize: 14, fontFamily: fonts.regular, color: colors.textPrimary },
  modalEmpty: {
    fontSize: 13,
    fontFamily: fonts.regular,
    color: colors.textSecondary,
    paddingVertical: spacing.md,
  },
  searchInput: {
    backgroundColor: colors.surfaceInput,
    borderRadius: radii.input,
    height: 46,
    paddingHorizontal: spacing.lg,
    fontSize: 14,
    fontFamily: fonts.regular,
    color: colors.textPrimary,
  },
  noticeCard: {
    flexDirection: 'row',
    gap: spacing.sm,
    backgroundColor: 'rgba(255,255,255,0.55)',
    borderRadius: radii.sm,
    padding: spacing.lg,
    borderLeftWidth: 3,
    borderLeftColor: colors.brand700,
  },
  noticeText: {
    flex: 1,
    fontSize: 12,
    fontFamily: fonts.regular,
    color: colors.textSecondary,
    lineHeight: 18,
  },
  noticeHelper: {
    marginTop: spacing.sm,
    fontSize: 12,
    fontFamily: fonts.regular,
    color: colors.textMuted,
    lineHeight: 17,
  },
  selectedMeta: {
    fontSize: 11,
    fontFamily: fonts.regular,
    color: colors.textMuted,
    marginTop: 1,
  },
  addPerson: {
    marginTop: spacing.md,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: spacing.sm,
    height: 50,
    borderRadius: radii.button,
    borderWidth: 1.5,
    borderColor: colors.brand700,
  },
  addPersonLabel: { fontSize: 14, fontFamily: fonts.semi, color: colors.brand700 },
});
