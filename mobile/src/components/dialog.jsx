import { Ionicons } from '@expo/vector-icons';
import { Modal, Pressable, StyleSheet, Text, View } from 'react-native';

import { colors, fonts, radii, spacing } from '../theme/tokens';

/**
 * The iCare dialog.
 *
 * Replaces the system Alert box, which looked like stock Android inside an app
 * that has its own purple identity. It is a real Modal, so the Android back
 * button and a tap outside close it through `onRequestClose`, and the buttons
 * have clear Cancel / Confirm roles.
 *
 * `tone="danger"` is for actions that cannot be undone (log out, delete).
 */
export function AppDialog({
  visible,
  icon = 'information-circle',
  tone = 'default',
  title,
  message,
  confirmLabel = 'OK',
  cancelLabel,
  onConfirm,
  onCancel,
  confirmLoading = false,
  children,
}) {
  const danger = tone === 'danger';

  return (
    <Modal
      visible={Boolean(visible)}
      transparent
      animationType="fade"
      statusBarTranslucent
      onRequestClose={onCancel || onConfirm}
    >
      <Pressable style={styles.backdrop} onPress={onCancel} accessibilityLabel="Close dialog">
        {/* The card swallows the press so a tap inside it does not dismiss. */}
        <Pressable style={styles.card} onPress={() => {}}>
          <View style={[styles.iconWrap, danger && styles.iconWrapDanger]}>
            <Ionicons
              name={icon}
              size={24}
              color={danger ? colors.danger : colors.brand700}
            />
          </View>

          {title ? <Text style={styles.title}>{title}</Text> : null}
          {message ? <Text style={styles.message}>{message}</Text> : null}
          {children}

          <View style={styles.actions}>
            {cancelLabel ? (
              <Pressable
                onPress={onCancel}
                style={({ pressed }) => [styles.button, styles.cancel, pressed && styles.ghostPressed]}
                accessibilityRole="button"
              >
                <Text style={styles.cancelLabel}>{cancelLabel}</Text>
              </Pressable>
            ) : null}
            <Pressable
              onPress={onConfirm}
              disabled={confirmLoading}
              style={({ pressed }) => [
                styles.button,
                danger ? styles.confirmDanger : styles.confirm,
                (pressed || confirmLoading) && styles.ghostPressed,
              ]}
              accessibilityRole="button"
            >
              <Text style={styles.confirmLabel}>
                {confirmLoading ? 'Please wait…' : confirmLabel}
              </Text>
            </Pressable>
          </View>
        </Pressable>
      </Pressable>
    </Modal>
  );
}

const styles = StyleSheet.create({
  backdrop: {
    flex: 1,
    backgroundColor: 'rgba(22,0,51,0.45)',
    alignItems: 'center',
    justifyContent: 'center',
    padding: spacing.xl,
  },
  card: {
    width: '100%',
    maxWidth: 360,
    backgroundColor: colors.surfaceRaised,
    borderRadius: radii.card,
    padding: spacing.xl,
    gap: spacing.sm,
    shadowColor: colors.brand900,
    shadowOpacity: 0.25,
    shadowRadius: 24,
    shadowOffset: { width: 0, height: 10 },
    elevation: 12,
  },
  iconWrap: {
    width: 48,
    height: 48,
    borderRadius: 24,
    backgroundColor: colors.lav100,
    alignItems: 'center',
    justifyContent: 'center',
  },
  iconWrapDanger: { backgroundColor: '#FBE2E0' },
  title: {
    marginTop: 4,
    fontSize: 17,
    fontFamily: fonts.semi,
    color: colors.textPrimary,
  },
  message: {
    fontSize: 13.5,
    lineHeight: 20,
    fontFamily: fonts.regular,
    color: colors.textSecondary,
  },
  actions: {
    flexDirection: 'row',
    justifyContent: 'flex-end',
    gap: spacing.sm,
    marginTop: spacing.md,
  },
  button: {
    minWidth: 96,
    paddingHorizontal: spacing.lg,
    paddingVertical: 12,
    borderRadius: radii.sm,
    alignItems: 'center',
    justifyContent: 'center',
  },
  cancel: { backgroundColor: 'transparent' },
  cancelLabel: { fontSize: 14, fontFamily: fonts.semi, color: colors.brand700 },
  confirm: { backgroundColor: colors.brand700 },
  confirmDanger: { backgroundColor: colors.danger },
  confirmLabel: { fontSize: 14, fontFamily: fonts.semi, color: colors.white },
  ghostPressed: { opacity: 0.75 },
});
