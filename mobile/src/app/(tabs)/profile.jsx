import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import { useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';

import { AppDialog } from '../../components/dialog';
import { PrimaryButton, ScreenBackground } from '../../components/ui';
import { useAuth } from '../../lib/auth';
import { formatDate, initials } from '../../lib/format';
import { colors, fonts, layout, radii, shadow, spacing } from '../../theme/tokens';

const ACCESS_LABEL = {
  active: 'Active',
  grace: 'Grace period',
  expired: 'Access ended',
  disabled: 'Disabled',
};

export default function ProfileScreen() {
  const router = useRouter();
  const { user, signOut } = useAuth();
  const [busy, setBusy] = useState(false);
  // One dialog at a time: null, 'logout' or 'settings'.
  const [dialog, setDialog] = useState(null);

  const accessState = user?.access_state || 'active';
  const accessLabel = ACCESS_LABEL[accessState] || ACCESS_LABEL.active;
  const isEnded = accessState === 'expired' || accessState === 'disabled';

  const confirmSignOut = async () => {
    setBusy(true);
    await signOut();
    setBusy(false);
    setDialog(null);
    router.replace('/(auth)/login');
  };

  const onAccountSettings = () => setDialog('settings');

  // Help and About have their own screens: the alerts could not hold the
  // status meanings, the anonymity rules and the version details.
  const onHelp = () => router.push('/help');
  const onAbout = () => router.push('/about');

  const rows = [
    { key: 'settings', icon: 'settings-outline', label: 'Account Settings', onPress: onAccountSettings },
    {
      key: 'password',
      icon: 'lock-closed-outline',
      label: 'Change Password',
      // Signed in, so the current password is the proof; the SIS-verified reset
      // stays on the sign-in screen for students who cannot get in.
      onPress: () => router.push('/(auth)/change-password'),
    },
    {
      key: 'notifications',
      icon: 'notifications-outline',
      label: 'Updates',
      onPress: () => router.push('/(tabs)/messages'),
    },
    { key: 'help', icon: 'help-circle-outline', label: 'Help & Support', onPress: onHelp },
    { key: 'about', icon: 'information-circle-outline', label: 'About iCare', onPress: onAbout },
  ];

  return (
    <ScreenBackground>
      {/* The title stays put. Only the body scrolls, and on a normal phone the
          body is short enough that it does not scroll at all. */}
      <View style={styles.header}>
        <Text style={styles.title}>Profile</Text>
        <Pressable
          style={styles.gear}
          onPress={onAccountSettings}
          hitSlop={8}
          accessibilityRole="button"
          accessibilityLabel="Account settings"
        >
          <Ionicons name="settings-outline" size={22} color={colors.white} />
        </Pressable>
      </View>

      {/* bounces: a short phone can still scroll, but the list does not bounce. */}
      <ScrollView
        contentContainerStyle={styles.content}
        showsVerticalScrollIndicator={false}
        bounces={false}
      >
        <View style={styles.identity}>
          <View style={styles.avatarWrap}>
            <View style={styles.avatar}>
              <Text style={styles.avatarText}>{initials(user?.full_name || user?.username)}</Text>
            </View>
            {user?.student ? (
              <View style={styles.verified}>
                <Ionicons name="checkmark" size={14} color={colors.white} />
              </View>
            ) : null}
          </View>

          <Text style={styles.name}>{user?.full_name || user?.username}</Text>
          {user?.student ? (
            <Text style={styles.studentId}>Student ID: {user.student.student_id}</Text>
          ) : null}

          <Text style={styles.access}>
            {accessLabel}
            {user?.access_expires_at ? ` · Access ends ${formatDate(user.access_expires_at)}` : ''}
          </Text>
          {isEnded ? (
            <Text style={styles.accessNote}>
              Your reports are kept, and you can still read your messages.
            </Text>
          ) : null}
        </View>

        <View style={styles.menu}>
          {rows.map((row, index) => (
            <Pressable
              key={row.key}
              onPress={row.onPress}
              style={({ pressed }) => [
                styles.row,
                index > 0 && styles.rowDivider,
                pressed && styles.rowPressed,
              ]}
              accessibilityRole="button"
            >
              <Ionicons name={row.icon} size={21} color={colors.brand700} />
              <Text style={styles.rowLabel}>{row.label}</Text>
              <Ionicons name="chevron-forward" size={18} color={colors.brand600} />
            </Pressable>
          ))}
        </View>

        <PrimaryButton label="Log Out" onPress={() => setDialog('logout')} loading={busy} />
      </ScrollView>

      <AppDialog
        visible={dialog === 'logout'}
        icon="log-out-outline"
        tone="danger"
        title="Log out of iCare?"
        message="Your reports and messages stay in iCare. You will need your account details to sign in again."
        cancelLabel="Cancel"
        confirmLabel="Log out"
        confirmLoading={busy}
        onCancel={() => setDialog(null)}
        onConfirm={confirmSignOut}
      />

      <AppDialog
        visible={dialog === 'settings'}
        icon="settings-outline"
        title="Account settings"
        message="Your iCare account comes from your school record. Contact your school staff to change your name or Student ID. To change your password, use Change Password."
        confirmLabel="OK"
        onConfirm={() => setDialog(null)}
        onCancel={() => setDialog(null)}
      />
    </ScreenBackground>
  );
}

const styles = StyleSheet.create({
  // On the artwork's purple band, like the greeting on Home.
  content: {
    flexGrow: 1,
    paddingHorizontal: spacing.xl,
    paddingBottom: layout.tabBarHeight + spacing.md,
  },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: spacing.xl,
    paddingTop: spacing.lg,
    paddingBottom: spacing.sm,
  },
  title: { fontSize: 24, fontFamily: fonts.bold, color: colors.white },
  gear: {
    width: 40,
    height: 40,
    borderRadius: 20,
    backgroundColor: 'rgba(255,255,255,0.16)',
    alignItems: 'center',
    justifyContent: 'center',
  },
  identity: { alignItems: 'center', marginTop: spacing.md, marginBottom: spacing.lg },
  avatarWrap: { width: 88, height: 88 },
  avatar: {
    width: 88,
    height: 88,
    borderRadius: 44,
    borderWidth: 3,
    borderColor: 'rgba(255,255,255,0.85)',
    backgroundColor: colors.brand700,
    alignItems: 'center',
    justifyContent: 'center',
  },
  avatarText: { color: colors.white, fontSize: 30, fontFamily: fonts.bold },
  verified: {
    position: 'absolute',
    right: 0,
    bottom: 2,
    width: 24,
    height: 24,
    borderRadius: 12,
    backgroundColor: colors.brand700,
    borderWidth: 2,
    borderColor: colors.white,
    alignItems: 'center',
    justifyContent: 'center',
  },
  name: {
    marginTop: spacing.sm,
    fontSize: 20,
    fontFamily: fonts.bold,
    color: colors.textPrimary,
    textAlign: 'center',
  },
  studentId: {
    marginTop: 2,
    fontSize: 14,
    fontFamily: fonts.regular,
    color: colors.textSecondary,
    textAlign: 'center',
  },
  access: {
    marginTop: spacing.sm,
    fontSize: 12,
    fontFamily: fonts.medium,
    color: colors.textMuted,
    textAlign: 'center',
  },
  accessNote: {
    marginTop: 2,
    fontSize: 12,
    fontFamily: fonts.regular,
    color: colors.textMuted,
    textAlign: 'center',
    paddingHorizontal: spacing.md,
  },
  menu: {
    backgroundColor: colors.surface,
    borderRadius: radii.card,
    marginBottom: spacing.lg,
    overflow: 'hidden',
    ...shadow.card,
  },
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    paddingHorizontal: spacing.lg,
    paddingVertical: 13,
  },
  rowDivider: { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: colors.lav400 },
  rowPressed: { backgroundColor: 'rgba(92,53,152,0.06)' },
  rowLabel: {
    flex: 1,
    fontSize: 15,
    fontFamily: fonts.regular,
    color: colors.textPrimary,
  },
});
