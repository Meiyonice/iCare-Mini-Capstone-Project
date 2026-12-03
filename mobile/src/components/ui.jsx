import { Ionicons } from '@expo/vector-icons';
import { StatusBar } from 'expo-status-bar';
import { useEffect, useRef } from 'react';
import {
  Animated,
  Easing,
  Image,
  Platform,
  Pressable,
  StyleSheet,
  Text,
  TextInput,
  useWindowDimensions,
  View,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import bgApp from '../../assets/brand/bg-app.png';
import bgAppAlt from '../../assets/brand/bg-app-2.png';
import bgSplash from '../../assets/brand/bg-splash.png';
import logoPale from '../../assets/brand/logo-pale.png';
import logoPurple from '../../assets/brand/logo-purple.png';
import { colors, fonts, radii, spacing, status as statusTokens } from '../theme/tokens';

// A browser window has no status bar, so the web build gets a phone-sized top
// inset instead of drawing content against the very edge.
const WEB_TOP_INSET = 44;

/**
 * Keep a safe-area inset inside a sane range.
 *
 * On the device the reported insets are not always trustworthy, and padding a
 * screen with a bogus one pushes the whole form past the bottom edge. A status
 * bar is never taller than ~64 and a navigation bar ~48, so anything larger is
 * treated as that maximum instead of being trusted.
 */
function screenInset(value, max) {
  return Number.isFinite(value) ? Math.min(Math.max(value, 0), max) : 0;
}

/**
 * Fades and lifts a block into place when it mounts, so a screen assembles
 * itself instead of appearing on one frame. Opacity and transform only, driven
 * on the native thread, so it stays smooth on a mid-range phone.
 */
export function Reveal({ children, delay = 0, offset = 14, style }) {
  const progress = useRef(new Animated.Value(0)).current;

  useEffect(() => {
    const animation = Animated.timing(progress, {
      toValue: 1,
      duration: 420,
      delay,
      easing: Easing.out(Easing.cubic),
      useNativeDriver: true,
    });
    animation.start();
    return () => animation.stop();
  }, [delay, progress]);

  return (
    <Animated.View
      style={[
        style,
        {
          opacity: progress,
          transform: [
            {
              translateY: progress.interpolate({
                inputRange: [0, 1],
                outputRange: [offset, 0],
              }),
            },
          ],
        },
      ]}
    >
      {children}
    </Animated.View>
  );
}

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
  const top = Math.max(
    screenInset(insets.top, 64),
    Platform.OS === 'web' ? WEB_TOP_INSET : 0,
  );
  const bottom = screenInset(insets.bottom, 48);

  return (
    <View style={styles.bg}>
      {/* Kept out of the touch path and in its own layer, so the artwork can
          never paint over the form. */}
      <Image
        source={variant === 'app2' ? bgAppAlt : bgApp}
        style={styles.art}
        resizeMode="cover"
        pointerEvents="none"
      />
      <View style={[styles.safe, { paddingTop: top, paddingBottom: bottom }, style]}>
        {children}
      </View>
    </View>
  );
}

/**
 * The branded launch screen: splash artwork, logo and wordmark.
 *
 * Used by the `/` splash route and by the root layout, which keeps it on screen
 * while the stored session is read. On a device the status and navigation bars
 * are real, so the lockup is centred inside the safe area, and its size follows
 * the window instead of being fixed at the artwork's 390-point design width.
 */
export function SplashArt() {
  const { width } = useWindowDimensions();
  const scale = Math.min(1, width / 390);

  return (
    <View style={styles.splash}>
      <StatusBar style="light" />
      <Image source={bgSplash} style={styles.splashArt} resizeMode="cover" pointerEvents="none" />
      {/* Centred on the artwork itself, with no inset padding: the lockup is
          decorative and never needs to clear the status or navigation bar. */}
      <View style={styles.splashContent}>
        <Reveal style={styles.splashLockup} delay={60} offset={22}>
          <Image
            source={logoPale}
            style={{
              width: Math.round(132 * scale),
              height: Math.round(132 * scale),
              marginBottom: spacing.md,
            }}
            resizeMode="contain"
          />
          <Text style={[styles.splashWordmark, { fontSize: Math.round(54 * scale) }]}>
            iCare
          </Text>
          <Text style={[styles.splashTagline, { fontSize: Math.round(17 * scale) }]}>
            You Share, I Care
          </Text>
        </Reveal>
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
  const scale = useRef(new Animated.Value(1)).current;

  // A short press-in dip gives the button a physical feel that a colour change
  // alone does not, and it is cheap to run on the native thread.
  const pressTo = (toValue) => {
    Animated.spring(scale, {
      toValue,
      speed: 40,
      bounciness: 0,
      useNativeDriver: true,
    }).start();
  };

  return (
    <Animated.View style={{ transform: [{ scale }] }}>
      <Pressable
        onPress={onPress}
        onPressIn={() => pressTo(0.97)}
        onPressOut={() => pressTo(1)}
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
    </Animated.View>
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
  // Written out rather than spread from StyleSheet.absoluteFillObject:
  // React Native 0.88 no longer exports that object (only `absoluteFill`), so
  // the spread silently dropped `position: 'absolute'`. The artwork then sat in
  // normal flow as a full-height child and pushed every screen's content to
  // y = screen height with zero height — the "only the background shows" bug.
  art: {
    position: 'absolute',
    top: 0,
    left: 0,
    right: 0,
    bottom: 0,
    zIndex: 0,
  },
  safe: { flex: 1, zIndex: 1 },
  splash: { flex: 1, backgroundColor: colors.brand900 },
  splashArt: {
    position: 'absolute',
    top: 0,
    left: 0,
    right: 0,
    bottom: 0,
    zIndex: 0,
  },
  splashContent: { flex: 1, alignItems: 'center', justifyContent: 'center', zIndex: 1 },
  splashLockup: { alignItems: 'center' },
  splashWordmark: {
    fontFamily: fonts.bold,
    color: colors.white,
    letterSpacing: 1,
  },
  splashTagline: {
    marginTop: spacing.xs,
    fontFamily: fonts.regular,
    fontStyle: 'italic',
    color: colors.white,
    opacity: 0.92,
  },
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
