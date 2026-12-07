import { useEffect, useRef, useState } from 'react';
import { AccessibilityInfo, Animated, Easing, StyleSheet, View } from 'react-native';
import Svg, { Defs, LinearGradient, Path, Rect, Stop } from 'react-native-svg';

import { colors } from '../theme/tokens';

/**
 * The shared, code-drawn screen background.
 *
 * Every screen used to sit on a large PNG. Those images could not scale past
 * their design width and were heavy to decode on a mid-range phone. This
 * component redraws the *same* artwork as vector paths, measured from the
 * original bitmaps (390×780): the deep purple arch across the top, the lavender
 * band tucked under it, the two faint arcs and the layered waves at the foot.
 *
 * Variants, matching the originals:
 *   app    – tall arch, light lavender field (bg-app.png)
 *   app2   – shallow arch with a lavender band, for content-heavy screens
 *            (bg-app-2.png)
 *   splash – deep purple field with the pale arc (bg-splash.png); the campus
 *            illustration is drawn by the splash screen on top of it
 *
 * Rules it keeps:
 *  - absolutely positioned behind the content, `pointerEvents="none"`, so it
 *    can never take a tap or interfere with scrolling;
 *  - motion is limited to transforms/opacity of two thin accent layers, so
 *    nothing repaints per frame;
 *  - loops stop on unmount and freeze when the device asks for reduced motion.
 */

// Paths are authored in the coordinate space of the original artwork.
const VB = { width: 390, height: 780 };

// Bottom of the tall arch, sampled from bg-app.png at seven x positions.
// Control points sit almost level at the crest, so the arch is a smooth dome
// rather than a corner at the centre.
const APP_ARCH = 'M -6 118 C 55 104, 135 62, 195 56 C 255 62, 335 94, 396 98';
// Bottom of the shallow arch, sampled from bg-app-2.png.
const APP2_ARCH = 'M -6 44 C 55 36, 140 22, 195 20 C 250 22, 335 30, 396 37';

// The crests of the two waves along the bottom edge, again sampled from the
// originals. Both variants share this foot.
const WAVE_LIGHT = 'M -6 655 C 60 662, 132 700, 195 706 C 258 700, 330 688, 396 684';
const WAVE_DEEP = 'M -6 738 C 60 744, 132 758, 195 760 C 258 754, 330 736, 396 726';

function closeToBottom(top, bottom = VB.height + 10) {
  // Keep the fill closed well past the viewport edge: the paths are measured on
  // a 780-unit box, but the SVG stretches to the real device height.
  return `${top} L 396 ${bottom} L -6 ${bottom} Z`;
}

function Waves({ light, deep, accent }) {
  return (
    <>
      <Path d={closeToBottom(WAVE_LIGHT)} fill={light} />
      <Path d={closeToBottom(WAVE_DEEP)} fill={deep} />
      <Path
        d={WAVE_LIGHT}
        stroke={accent}
        strokeWidth={3}
        fill="none"
        opacity={0.85}
      />
      <Path
        d={WAVE_DEEP}
        stroke={accent}
        strokeWidth={2}
        fill="none"
        opacity={0.45}
      />
    </>
  );
}

/** One slowly drifting layer. Kept as its own component so each loop owns its value. */
function Drifting({ config, reduced, style, children }) {
  const movement = useRef(new Animated.Value(0)).current;

  useEffect(() => {
    if (reduced) {
      movement.setValue(0);
      return undefined;
    }
    const loop = Animated.loop(
      Animated.sequence([
        Animated.timing(movement, {
          toValue: 1,
          duration: config.duration,
          delay: config.delay || 0,
          easing: Easing.inOut(Easing.sin),
          useNativeDriver: true,
        }),
        Animated.timing(movement, {
          toValue: 0,
          duration: config.duration,
          easing: Easing.inOut(Easing.sin),
          useNativeDriver: true,
        }),
      ]),
    );
    loop.start();
    return () => loop.stop();
  }, [config.delay, config.duration, movement, reduced]);

  const translateX = movement.interpolate({
    inputRange: [0, 1],
    outputRange: [-config.drift, config.drift],
  });
  const translateY = movement.interpolate({
    inputRange: [0, 1],
    outputRange: [0, -config.drift / 3],
  });

  return (
    <Animated.View style={[style, { transform: [{ translateX }, { translateY }] }]}>
      {children}
    </Animated.View>
  );
}

const ACCENT_DRIFT = [{ key: 'accent', drift: 9, duration: 15000, delay: 0 }];

export function WaveBackdrop({ variant = 'app' }) {
  const reduced = useReducedMotion();
  const shallow = variant === 'app2';
  const splash = variant === 'splash';

  const arch = shallow ? APP2_ARCH : APP_ARCH;

  return (
    <View
      style={[styles.stage, splash && styles.stageSplash]}
      pointerEvents="none"
      accessible={false}
    >
      <Svg
        width="100%"
        height="100%"
        viewBox={`0 0 ${VB.width} ${VB.height}`}
        preserveAspectRatio="xMidYMid slice"
      >
        <Defs>
          <LinearGradient id="icare-surface" x1="0" y1="0" x2="0" y2="1">
            <Stop offset="0" stopColor={splash ? '#543090' : '#d3b9f0'} />
            <Stop offset="0.45" stopColor={splash ? '#543090' : '#d9c2f2'} />
            <Stop offset="1" stopColor={splash ? '#4f2c88' : '#ccb2ec'} />
          </LinearGradient>
          <LinearGradient id="icare-arch" x1="0" y1="0" x2="1" y2="0.6">
            <Stop offset="0" stopColor="#4f2a8a" />
            <Stop offset="0.5" stopColor="#482484" />
            <Stop offset="1" stopColor="#4c2887" />
          </LinearGradient>
        </Defs>

        {/* Base field. */}
        <Rect x="0" y="0" width={VB.width} height={VB.height} fill="url(#icare-surface)" />

        {/* The pale arc band of the splash artwork. */}
        {splash ? (
          <>
            <Path
              d="M -6 214 C 60 168, 132 132, 195 120 C 258 132, 330 162, 396 202 L 396 262 C 330 222, 258 190, 195 178 C 132 190, 60 226, -6 272 Z"
              fill="#6f479f"
              opacity={0.55}
            />
            <Path
              d="M -6 214 C 60 168, 132 132, 195 120 C 258 132, 330 162, 396 202"
              stroke="#a98acd"
              strokeWidth={2.5}
              fill="none"
              opacity={0.5}
            />
          </>
        ) : null}

        {/* Top arch, in the deep purple of the app bar. */}
        <Path d={closeToBottom(arch, 0)} fill="url(#icare-arch)" />
        <Path d={arch} stroke="#543090" strokeWidth={shallow ? 0 : 18} fill="none" />
        <Path
          d={arch}
          stroke={shallow ? '#9a74c0' : '#8f6bb4'}
          strokeWidth={shallow ? 2 : 8}
          fill="none"
          opacity={0.9}
        />

        {/* The lavender band folded under the arch on the list/form variant. */}
        {shallow ? (
          <Path
            d={`${APP2_ARCH} L 396 131 C 330 138, 258 142, 195 138 C 132 142, 58 136, -6 130 Z`}
            fill="#cba9ec"
            opacity={0.85}
          />
        ) : null}

        {/* Two faint arcs, the layering that keeps the flat field from reading
            as a single block of colour. */}
        <Path
          d="M -6 268 C 90 232, 250 268, 396 214"
          stroke={splash ? '#6a4499' : '#d7c0f2'}
          strokeWidth={2}
          fill="none"
          opacity={0.7}
        />
        <Path
          d="M -6 300 C 100 262, 250 296, 396 244"
          stroke={splash ? '#603c94' : '#d3b9f0'}
          strokeWidth={1.5}
          fill="none"
          opacity={0.55}
        />

        <Waves
          light={splash ? '#cc9ce4' : '#cba8e6'}
          deep={splash ? '#9c6ccc' : '#9b6bcc'}
          accent={splash ? '#b98be0' : '#b490d8'}
        />
      </Svg>

      {/* A pale wash lifts the middle of the screen so cards keep their contrast
          without a photograph behind them. The splash skips it. */}
      {splash ? null : <View style={styles.wash} />}

      {/* Slow drift on the wave accents only: the artwork stays crisp. */}
      <Drifting
        config={ACCENT_DRIFT[0]}
        reduced={reduced}
        style={styles.accentLayer}
      >
        <Svg
          width="100%"
          height="100%"
          viewBox={`0 0 ${VB.width} ${VB.height}`}
          preserveAspectRatio="xMidYMid slice"
        >
          <Path
            d={WAVE_LIGHT}
            stroke={splash ? '#e2bdf5' : '#d7bcf3'}
            strokeWidth={1.5}
            fill="none"
            opacity={0.5}
          />
          <Path
            d={WAVE_DEEP}
            stroke={splash ? '#c79bea' : '#c9a8ee'}
            strokeWidth={1.5}
            fill="none"
            opacity={0.35}
          />
        </Svg>
      </Drifting>
    </View>
  );
}

/** True when the operating system asks apps to avoid motion. */
function useReducedMotion() {
  const [reduced, setReduced] = useState(false);

  useEffect(() => {
    let mounted = true;
    AccessibilityInfo.isReduceMotionEnabled?.()
      .then((value) => {
        if (mounted) setReduced(Boolean(value));
      })
      .catch(() => {});
    const subscription = AccessibilityInfo.addEventListener?.(
      'reduceMotionChanged',
      (value) => setReduced(Boolean(value)),
    );
    return () => {
      mounted = false;
      subscription?.remove?.();
    };
  }, []);

  return reduced;
}

const styles = StyleSheet.create({
  stage: {
    position: 'absolute',
    top: 0,
    left: 0,
    right: 0,
    bottom: 0,
    overflow: 'hidden',
    backgroundColor: colors.lav200,
  },
  stageSplash: { backgroundColor: colors.brand900 },
  accentLayer: {
    ...StyleSheet.absoluteFillObject,
  },
  wash: {
    position: 'absolute',
    top: '46%',
    left: 0,
    right: 0,
    bottom: 0,
    backgroundColor: colors.lav100,
    opacity: 0.22,
  },
});
