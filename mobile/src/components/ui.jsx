import { Ionicons } from '@expo/vector-icons';
import { StatusBar } from 'expo-status-bar';
import { useEffect, useState } from 'react';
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
import { useReducedMotion } from 'react-native-reanimated';

import logoPale from '../../assets/brand/logo-pale.png';
import logoPurple from '../../assets/brand/logo-purple.png';
import { WaveBackdrop } from './background';
import { colors, fonts, radii, spacing, status as statusTokens } from '../theme/tokens';
import { useKeyboardShift } from '../lib/keyboard';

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
/** One stable Animated.Value for the life of the component. */
function useAnimatedValue(initial) {
  const [value] = useState(() => new Animated.Value(initial));
  return value;
}

export function Reveal({ children, delay = 0, offset = 14, style }) {
  const progress = useAnimatedValue(0);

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
 * Full-screen background behind a screen.
 *
 * `variant="auth"`    — the deeper top band (welcome, sign-in, verification, home).
 * `variant="compact"` — the shallow top band (lists, forms, report screens).
 * `variant="splash"`  — the dark launch screen; SplashArt below uses it.
 *
 * The older names `app` and `app2` still work as aliases.
 *
 * The background is drawn in code (see components/background.jsx): layered
 * waves and slowly drifting rings instead of a large PNG. It sits behind the
 * content, ignores touches, and every screen keeps its own top spacing.
 */
export function ScreenBackground({ children, style, variant = 'app' }) {
  const insets = useSafeAreaInsets();
  const top = Math.max(
    screenInset(insets.top, 64),
    Platform.OS === 'web' ? WEB_TOP_INSET : 0,
  );
  const bottom = screenInset(insets.bottom, 48);
  // The keyboard must give the content less room, not squish the artwork. The
  // WaveBackdrop is absolutely positioned and keeps its size; the content view
  // loses the keyboard height, so a scroll view above it gets shorter and the
  // focused input stays visible.
  const keyboardHeight = useKeyboardShift();

  return (
    <View style={styles.bg}>
      <WaveBackdrop variant={variant} />
      <View
        style={[
          styles.safe,
          { paddingTop: top, paddingBottom: keyboardHeight > 0 ? keyboardHeight : bottom },
          style,
        ]}
      >
        {children}
      </View>
    </View>
  );
}

/**
 * The branded launch screen: the school illustration, logo and wordmark, on
 * the same code-drawn background every other screen uses.
 *
 * Used by the `/` splash route and by the root layout, which keeps it on screen
 * while the stored session is read. On a device the status and navigation bars
 * are real, so the lockup is centred inside the safe area, and its size follows
 * the window instead of being fixed at a 390-point design width.
 */
export function SplashArt({ fontsReady = true }) {
  const { width } = useWindowDimensions();
  const scale = Math.min(1, width / 390);
  const reduceMotion = useReducedMotion();
  const pulse = useAnimatedValue(0);

  // A slow breath under the lockup: the launch screen stays alive while its
  // waves drift behind it, and the move is gentle enough not to distract.
  useEffect(() => {
    if (reduceMotion) return undefined;
    const loop = Animated.loop(
      Animated.sequence([
        Animated.timing(pulse, {
          toValue: 1,
          duration: 2200,
          easing: Easing.inOut(Easing.sin),
          useNativeDriver: true,
        }),
        Animated.timing(pulse, {
          toValue: 0,
          duration: 2200,
          easing: Easing.inOut(Easing.sin),
          useNativeDriver: true,
        }),
      ]),
    );
    loop.start();
    return () => loop.stop();
  }, [pulse, reduceMotion]);

  return (
    <View style={styles.splash}>
      <StatusBar style="light" />
      {/* The campus illustration is part of the splash backdrop now, where it
          sits behind the foot waves as in the reference. */}
      <WaveBackdrop variant="splash" />
      <View style={styles.splashContent}>
        {/* Centred on the background itself, with no inset padding: the lockup is
          decorative and never needs to clear the status or navigation bar. */}
        <Animated.View
          style={{
            transform: [
              {
                scale: pulse.interpolate({ inputRange: [0, 1], outputRange: [1, 1.03] }),
              },
            ],
          }}
        >
          {/* The lockup waits for the brand font. Rendering it first in the
              system font and swapping it mid-entrance was the jump the start
              screen showed. */}
          {fontsReady ? (
            <Reveal style={styles.splashLockup} delay={60} offset={22}>
              <Image
                source={logoPale}
                style={{
                  width: Math.round(104 * scale),
                  height: Math.round(104 * scale),
                  marginBottom: spacing.sm,
                }}
                resizeMode="contain"
              />
              <Text style={[styles.splashWordmark, { fontSize: Math.round(46 * scale) }]}>
                iCare
              </Text>
              <Text style={[styles.splashTagline, { fontSize: Math.round(16 * scale) }]}>
                You Share, I Care
              </Text>
            </Reveal>
          ) : null}
        </Animated.View>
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
  const scale = useAnimatedValue(1);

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

export function Field({
  icon,
  label,
  placeholder,
  value,
  onChangeText,
  secure,
  onToggleSecure,
  testID,
  keyboardType,
  returnKeyType,
  onSubmitEditing,
  // React 19 passes `ref` as an ordinary prop, so the parent can focus the next
  // field from the keyboard's Next key.
  ref,
  // Sign-in and registration ask for two obvious fields each, where a label
  // above the box repeats the placeholder word for word. `compact` drops the
  // visible label and lets the placeholder name the field; the accessibility
  // label still comes from `label`, so nothing is lost to a screen reader.
  compact = false,
}) {
  // A placeholder is a hint, not a label: it vanishes as soon as the student
  // types, and a screen reader cannot be relied on to announce it once the
  // field has content. The visible label above the input names the field for
  // everyone, and is also what assistive technology announces for it. The
  // placeholder stays behind as an example.
  const name = label || placeholder;
  const labelId = testID ? `${testID}-label` : undefined;

  return (
    <View style={styles.fieldGroup}>
      {label && !compact ? (
        <Text style={styles.fieldLabel} nativeID={labelId}>
          {label}
        </Text>
      ) : null}
      <View style={styles.field}>
        <Ionicons name={icon} size={20} color={colors.brand600} style={styles.fieldIcon} />
        <TextInput
          ref={ref}
          style={styles.input}
          placeholder={placeholder}
          placeholderTextColor={colors.textMuted}
          value={value}
          onChangeText={onChangeText}
          secureTextEntry={Boolean(secure)}
          autoCapitalize="none"
          autoCorrect={false}
          keyboardType={keyboardType}
          returnKeyType={returnKeyType}
          onSubmitEditing={onSubmitEditing}
          testID={testID}
          accessibilityLabel={name}
          accessibilityLabelledBy={compact ? undefined : labelId}
        />
        {onToggleSecure ? (
          <Pressable
            onPress={onToggleSecure}
            hitSlop={10}
            accessibilityRole="button"
            accessibilityLabel={secure ? 'Show password' : 'Hide password'}
          >
            <Ionicons
              name={secure ? 'eye-outline' : 'eye-off-outline'}
              size={20}
              color={colors.brand600}
            />
          </Pressable>
        ) : null}
      </View>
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
  // The deep wave colour, so any edge the artwork does not reach reads as part
  // of the foot of the waves instead of a lavender rectangle.
  bg: { flex: 1, backgroundColor: colors.waveDeep },
  safe: { flex: 1, zIndex: 1 },
  splash: { flex: 1, backgroundColor: colors.brand900 },
  // zIndex keeps the lockup above WaveBackdrop, which is drawn at zIndex 0.
  splashContent: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    zIndex: 1,
    paddingBottom: spacing.xxxl,
  },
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
  fieldGroup: { gap: 6 },
  fieldLabel: {
    marginLeft: spacing.xs,
    fontSize: 13,
    fontFamily: fonts.semi,
    color: colors.textSecondary,
  },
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
