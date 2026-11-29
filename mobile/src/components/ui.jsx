import { Ionicons } from '@expo/vector-icons';
import { Image, Platform, Pressable, StyleSheet, Text, TextInput, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import bgApp from '../../assets/brand/bg-app.png';
import bgAppAlt from '../../assets/brand/bg-app-2.png';
import logoPale from '../../assets/brand/logo-pale.png';
import logoPurple from '../../assets/brand/logo-purple.png';
import { colors, fonts, radii, spacing, status as statusTokens } from '../theme/tokens';

// A browser window has no status bar, so the web build gets a phone-sized top
// inset instead of drawing content against the very edge.
const WEB_TOP_INSET = 44;

/**
 * Full-screen artwork behind a screen.
 *
 * `variant="app"`   — the deeper top band (auth screens, home).
 * `variant="app2"`  — the shallow top band (lists and report forms).
 *
 * The artwork is used at full strength: no white layer, so each screen keeps
 * its content below the band with its own top spacing.
 */
export function ScreenBackground({ children, style, variant = 'app' }) {
  const insets = useSafeAreaInsets();
  const top = Math.max(insets.top, Platform.OS === 'web' ? WEB_TOP_INSET : 0);

  return (
    <View style={styles.bg}>
      {/*
       * A plain absolute Image, not ImageBackground: on web the background
       * wrapper kept the artwork at its natural 780px height and left a bare
       * strip under the content on taller screens.
       */}
      <Image
        source={variant === 'app2' ? bgAppAlt : bgApp}
        style={styles.art}
        resizeMode="cover"
      />
      <View style={[styles.safe, { paddingTop: top, paddingBottom: insets.bottom }, style]}>
        {children}
      </View>
    </View>
  );
}

export function BrandMark({ size = 64, variant = 'purple' }) {
  return (
    <Image
      source={variant === 'pale' ? logoPale : logoPurple}
      style={{ width: size, height: size }}
      resizeMode="contain"
    />
  );
}

export function TopBar({ title, onBack, right }) {
  // ScreenBackground already applies the safe-area inset, so this only needs
  // its own breathing room.
  return (
    <View style={styles.topBar}>
      <Pressable
        onPress={onBack}
        style={styles.backButton}
        hitSlop={8}
        accessibilityRole="button"
        accessibilityLabel="Go back"
      >
        <Ionicons name="arrow-back" size={20} color={colors.brand700} />
      </Pressable>
      <Text style={styles.topBarTitle} numberOfLines={1}>
        {title}
      </Text>
      {right ? <View style={{ minWidth: 40 }}>{right}</View> : null}
    </View>
  );
}

export function PrimaryButton({ label, onPress, disabled, loading, variant = 'solid' }) {
  const isGhost = variant === 'ghost';
  return (
    <Pressable
      onPress={onPress}
      disabled={disabled || loading}
      style={({ pressed }) => [
        styles.button,
        isGhost && styles.buttonGhost,
        (disabled || loading) && styles.buttonDisabled,
        pressed && !disabled && !loading && styles.buttonPressed,
      ]}
      accessibilityRole="button"
    >
      <Text style={[styles.buttonLabel, isGhost && styles.buttonGhostLabel]}>
        {loading ? 'Please wait…' : label}
      </Text>
    </Pressable>
  );
}

export function Field({ icon, placeholder, value, onChangeText, secure, onToggleSecure, testID, keyboardType }) {
  return (
    <View style={styles.field}>
      <Ionicons name={icon} size={20} color={colors.brand600} style={styles.fieldIcon} />
      <TextInput
        style={styles.input}
        placeholder={placeholder}
        placeholderTextColor={colors.textMuted}
        value={value}
        onChangeText={onChangeText}
        secureTextEntry={Boolean(secure)}
        autoCapitalize="none"
        autoCorrect={false}
        keyboardType={keyboardType}
        testID={testID}
      />
      {onToggleSecure ? (
        <Pressable onPress={onToggleSecure} hitSlop={10}>
          <Ionicons
            name={secure ? 'eye-off-outline' : 'eye-outline'}
            size={20}
            color={colors.brand600}
          />
        </Pressable>
      ) : null}
    </View>
  );
}

export function StatusPill({ status, label, compact }) {
  const tone = statusTokens[status] || statusTokens.submitted;
  return (
    <View
      style={[
        styles.pill,
        { backgroundColor: tone.bg },
        compact && { paddingHorizontal: 10, paddingVertical: 3 },
      ]}
    >
      <Text style={[styles.pillText, { color: tone.fg }, compact && { fontSize: 11 }]}>
        {label || tone.label}
      </Text>
    </View>
  );
}

export function SectionHeader({ title, actionLabel, onAction }) {
  return (
    <View style={styles.sectionHeader}>
      <Text style={styles.sectionTitle}>{title}</Text>
      {actionLabel ? (
        <Pressable onPress={onAction} hitSlop={8}>
          <Text style={styles.sectionAction}>{actionLabel}</Text>
        </Pressable>
      ) : null}
    </View>
  );
}

export function ErrorBanner({ message }) {
  if (!message) return null;
  return (
    <View style={styles.errorBanner}>
      <Ionicons name="alert-circle-outline" size={16} color={colors.danger} />
      <Text style={styles.errorText}>{message}</Text>
    </View>
  );
}

export function EmptyState({ icon = 'document-text-outline', title, message }) {
  return (
    <View style={styles.empty}>
      <Ionicons name={icon} size={42} color={colors.brand600} />
      <Text style={styles.emptyTitle}>{title}</Text>
      {message ? <Text style={styles.emptyMessage}>{message}</Text> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  bg: { flex: 1, backgroundColor: colors.lav200 },
  // Explicit width/height: on web the image wrapper keeps the artwork's own
  // 390x780 size otherwise and stops short of the bottom of the screen.
  art: {
    ...StyleSheet.absoluteFillObject,
    width: '100%',
    height: '100%',
  },
  safe: { flex: 1 },
  topBar: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: spacing.xl,
    // Clears the artwork's top band when the shallow variant is in use.
    paddingTop: spacing.xxl,
    paddingBottom: spacing.md,
    gap: spacing.md,
  },
  backButton: {
    width: 40,
    height: 40,
    borderRadius: 20,
    backgroundColor: 'rgba(255,255,255,0.65)',
    alignItems: 'center',
    justifyContent: 'center',
  },
  topBarTitle: {
    fontSize: 22,
    fontFamily: fonts.bold,
    color: colors.textPrimary,
    flex: 1,
  },
  button: {
    height: 56,
    borderRadius: radii.button,
    backgroundColor: colors.brand700,
    alignItems: 'center',
    justifyContent: 'center',
  },
  buttonGhost: {
    backgroundColor: 'transparent',
    borderWidth: 1.5,
    borderColor: colors.brand700,
  },
  buttonDisabled: { opacity: 0.55 },
  buttonPressed: { opacity: 0.9 },
  buttonLabel: {
    color: colors.white,
    fontSize: 17,
    fontFamily: fonts.semi,
  },
  buttonGhostLabel: { color: colors.brand700 },
  field: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: colors.surfaceInput,
    borderRadius: radii.input,
    paddingHorizontal: spacing.lg,
    height: 58,
  },
  fieldIcon: { marginRight: spacing.md },
  input: {
    flex: 1,
    fontSize: 15,
    fontFamily: fonts.regular,
    color: colors.textPrimary,
    paddingVertical: 0,
  },
  pill: {
    borderRadius: radii.pill,
    paddingHorizontal: 12,
    paddingVertical: 4,
    alignSelf: 'flex-start',
  },
  pillText: { fontSize: 12, fontFamily: fonts.medium },
  sectionHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    marginBottom: spacing.md,
  },
  sectionTitle: {
    fontSize: 18,
    fontFamily: fonts.bold,
    color: colors.textPrimary,
  },
  sectionAction: {
    fontSize: 14,
    fontFamily: fonts.medium,
    color: colors.brand700,
  },
  errorBanner: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    backgroundColor: '#FBE2E0',
    borderRadius: radii.sm,
    padding: spacing.md,
    marginBottom: spacing.md,
  },
  errorText: { color: colors.danger, fontSize: 13, flex: 1, fontFamily: fonts.regular },
  empty: {
    alignItems: 'center',
    justifyContent: 'center',
    paddingVertical: spacing.xxxl,
    gap: spacing.sm,
  },
  emptyTitle: { fontSize: 16, fontFamily: fonts.semi, color: colors.textPrimary },
  emptyMessage: {
    fontSize: 13,
    fontFamily: fonts.regular,
    color: colors.textSecondary,
    textAlign: 'center',
    paddingHorizontal: spacing.xl,
  },
});
