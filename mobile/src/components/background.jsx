import { useEffect, useRef } from 'react';
import { StyleSheet, useWindowDimensions, View } from 'react-native';
import Animated, {
  Easing,
  interpolate,
  useAnimatedStyle,
  useReducedMotion,
  useSharedValue,
  withDelay,
  withRepeat,
  withSequence,
  withSpring,
  withTiming,
} from 'react-native-reanimated';
import Svg, { Defs, LinearGradient, Path, Rect, Stop } from 'react-native-svg';

import campus from '../../assets/brand/school-campus.png';

/**
 * The shared, code-drawn screen background.
 *
 * Usage: `<ScreenBackground variant="auth">` in components/ui.jsx wraps any
 * screen. Three looks:
 *   splash  — dark field, the pale band across the top, the school drawing and
 *             the waves at the foot (the launch screen);
 *   auth    — the deep dark cap at the top (welcome, sign-in, verification,
 *             create account, home, profile, notifications, help);
 *   compact — the shallow cap (lists, forms and report screens).
 * The older names `app` and `app2` still work as aliases.
 *
 * Tuning:
 *   - a wave    — `d` (path), `fill`, `opacity`, `amp` (sideways travel as a
 *                 share of the screen width), `dur` (ms per pass) and `phase`
 *                 (where in the loop it starts);
 *   - a look    — `bgGradient` stops, `topVbH` (how tall the top band is) and
 *                 `edgeVignette` (the soft purple edge on the light looks);
 *   - the school drawing — `SchoolIllustration` (size, place, float).
 *
 * Rules it keeps:
 *   - it sits behind the content, ignores touches, and never scrolls;
 *   - the top and the foot are separate layers, so each stays pinned to its own
 *     edge on a small phone, a tablet or a landscape window;
 *   - the opening move plays once per app run, so navigating never replays it;
 *   - motion freezes when the device asks for less motion.
 */

const VB_W = 390;
const OVERSCAN = 1.28; // Extra width so horizontal wave drift never exposes edges

/* ------------------------------------------------------------------ */
/*  Exact Figma Curve Paths (390-wide viewBox)                         */
/* ------------------------------------------------------------------ */

const BOTTOM_VB_H = 195;

// Matches the sweeping left-to-right valley across all 3 Figma frames
const BOTTOM_WAVES = [
  // 1. Back translucent wave (high on left, dips deep right-of-center)
  {
    d: 'M -40 15 C 65 20, 145 145, 255 152 C 325 156, 375 122, 430 105 L 430 195 L -40 195 Z',
    fill: '#A27CD6',
    opacity: 0.55,
    amp: 0.055,
    dur: 8500,
    phase: 0.1,
  },
  // 2. Mid light-lavender ribbon
  {
    d: 'M -40 48 C 55 32, 135 155, 245 168 C 315 175, 375 132, 430 116 L 430 195 L -40 195 Z',
    fill: '#D3B5F2',
    opacity: 0.95,
    amp: 0.045,
    dur: 10000,
    phase: 0.45,
  },
  // 3. Foreground medium-purple wave
  {
    d: 'M -40 128 C 45 92, 125 172, 235 184 C 310 190, 365 148, 430 136 L 430 195 L -40 195 Z',
    fill: '#9B73D1',
    opacity: 1,
    amp: 0.065,
    dur: 7200,
    phase: 0.8,
  },
];

const VARIANTS = {
  splash: {
    bgGradient: [
      { offset: '0%', color: '#4B2B82' },
      { offset: '55%', color: '#563391' },
      { offset: '100%', color: '#4E2D87' },
    ],
    edgeVignette: false,
    topVbH: 220,
    top: [
      // Subtle upper haze arch
      {
        d: 'M -40 145 C 65 75, 165 45, 255 62 C 325 75, 380 115, 430 140 L 430 0 L -40 0 Z',
        fill: '#653FA6',
        opacity: 0.45,
        amp: 0.05,
        dur: 9500,
        phase: 0.2,
      },
      // Main translucent lavender swoosh ribbon
      {
        d: 'M -40 185 C 55 100, 155 62, 250 74 C 325 84, 380 112, 430 135 L 430 105 C 375 90, 315 74, 240 70 C 145 65, 50 112, -40 212 Z',
        fill: '#B796E3',
        opacity: 0.55,
        amp: 0.06,
        dur: 8000,
        phase: 0.6,
      },
    ],
    bottom: BOTTOM_WAVES,
    school: true,
  },

  auth: {
    bgGradient: [
      { offset: '0%', color: '#C5A5E8' },
      { offset: '35%', color: '#D7BDF3' },
      { offset: '100%', color: '#DFC7F7' },
    ],
    edgeVignette: true,
    topVbH: 185,
    top: [
      // Lower translucent highlight swoosh
      {
        d: 'M -40 180 C 60 110, 150 72, 235 76 C 315 80, 375 112, 430 142 L 430 0 L -40 0 Z',
        fill: '#E5D1FA',
        opacity: 0.5,
        amp: 0.045,
        dur: 9500,
        phase: 0.25,
      },
      // Mid-tone lavender ribbon crossing behind the dark cap
      {
        d: 'M -40 142 C 65 82, 160 66, 255 78 C 325 88, 380 104, 430 116 L 430 0 L -40 0 Z',
        fill: '#9772CD',
        opacity: 0.75,
        amp: 0.055,
        dur: 8200,
        phase: 0.65,
      },
      // Main dark purple convex arch cap
      {
        d: 'M -40 0 L 430 0 L 430 152 C 365 122, 295 74, 210 74 C 125 74, 45 118, -40 156 Z',
        fill: '#482980',
        opacity: 1,
        amp: 0.035,
        dur: 11000,
        phase: 0,
      },
    ],
    bottom: BOTTOM_WAVES,
    school: false,
  },

  // The home screen writes its greeting in white, so its cap is deeper than the
  // other light screens and the words stay on the dark field.
  hero: {
    bgGradient: [
      { offset: '0%', color: '#C5A5E8' },
      { offset: '35%', color: '#D7BDF3' },
      { offset: '100%', color: '#DFC7F7' },
    ],
    edgeVignette: true,
    topVbH: 285,
    top: [
      {
        d: 'M -40 280 C 60 210, 150 172, 235 176 C 315 180, 375 212, 430 242 L 430 0 L -40 0 Z',
        fill: '#E5D1FA',
        opacity: 0.5,
        amp: 0.045,
        dur: 9500,
        phase: 0.25,
      },
      {
        d: 'M -40 240 C 65 180, 160 166, 255 178 C 325 188, 380 204, 430 216 L 430 0 L -40 0 Z',
        fill: '#9772CD',
        opacity: 0.75,
        amp: 0.055,
        dur: 8200,
        phase: 0.65,
      },
      {
        d: 'M -40 0 L 430 0 L 430 272 C 365 250, 295 205, 210 205 C 125 205, 45 245, -40 272 Z',
        fill: '#482980',
        opacity: 1,
        amp: 0.035,
        dur: 11000,
        phase: 0,
      },
    ],
    bottom: BOTTOM_WAVES,
    school: false,
  },

  compact: {
    bgGradient: [
      { offset: '0%', color: '#C5A5E8' },
      { offset: '35%', color: '#D7BDF3' },
      { offset: '100%', color: '#DFC7F7' },
    ],
    edgeVignette: true,
    topVbH: 95,
    top: [
      // Subtle lower highlight ribbon
      {
        d: 'M -40 82 C 70 48, 160 32, 245 34 C 320 36, 380 48, 430 58 L 430 0 L -40 0 Z',
        fill: '#E5D1FA',
        opacity: 0.45,
        amp: 0.045,
        dur: 9500,
        phase: 0.25,
      },
      // Mid-tone lavender ribbon
      {
        d: 'M -40 62 C 75 36, 165 28, 255 34 C 325 38, 380 44, 430 48 L 430 0 L -40 0 Z',
        fill: '#9772CD',
        opacity: 0.75,
        amp: 0.055,
        dur: 8200,
        phase: 0.65,
      },
      // Thin dark purple convex top bar
      {
        d: 'M -40 0 L 430 0 L 430 62 C 360 48, 285 30, 205 30 C 120 30, 45 48, -40 64 Z',
        fill: '#482980',
        opacity: 1,
        amp: 0.035,
        dur: 11000,
        phase: 0,
      },
    ],
    bottom: BOTTOM_WAVES,
    school: false,
  },
};

// One opening move per app run: every screen mounts its own background, and a
// replay on each navigation reads as a flicker.
let introPlayed = false;

/* ------------------------------------------------------------------ */
/*  Animated Wave Layer                                                */
/* ------------------------------------------------------------------ */

function WaveLayer({ shape, vbH, screenW, edge, index, reduceMotion, playIntro }) {
  // Scales height proportionally to screen width, clamped for tablets/landscape
  const rawH = (vbH / VB_W) * screenW;
  const h = Math.min(rawH, vbH * 1.35);

  const drift = useSharedValue(shape.phase);
  const intro = useSharedValue(0);

  useEffect(() => {
    if (reduceMotion || !playIntro) {
      intro.value = 1;
    } else {
      intro.value = withDelay(index * 100, withSpring(1, { damping: 18, stiffness: 75 }));
    }

    if (reduceMotion) return;

    drift.value = withRepeat(
      withSequence(
        withTiming(1, {
          duration: shape.dur * (1 - shape.phase),
          easing: Easing.inOut(Easing.sin),
        }),
        withTiming(0, {
          duration: shape.dur,
          easing: Easing.inOut(Easing.sin),
        }),
        withTiming(shape.phase, {
          duration: shape.dur * shape.phase,
          easing: Easing.inOut(Easing.sin),
        }),
      ),
      -1,
      false,
    );
  }, [reduceMotion, playIntro, index, shape.dur, shape.phase, drift, intro]);

  // The dependency array is explicit: on web the Babel plugin may be skipped,
  // and Reanimated then warns and would not react to a change.
  const animatedStyle = useAnimatedStyle(() => {
    const dx = interpolate(drift.value, [0, 1], [-shape.amp, shape.amp]) * screenW;
    const dy = (edge === 'top' ? -1 : 1) * h * 0.35 * (1 - intro.value);

    return {
      opacity: interpolate(intro.value, [0, 1], [0, 1]),
      transform: [{ translateX: dx }, { translateY: dy }],
    };
  }, [drift, intro, edge, h, screenW, shape.amp]);

  return (
    <Animated.View
      pointerEvents="none"
      style={[
        styles.layer,
        {
          width: screenW * OVERSCAN,
          height: h,
          left: -screenW * ((OVERSCAN - 1) / 2),
        },
        edge === 'top' ? { top: 0 } : { bottom: 0 },
        animatedStyle,
      ]}
    >
      <Svg
        width="100%"
        height="100%"
        viewBox={`0 0 ${VB_W} ${vbH}`}
        preserveAspectRatio="none"
      >
        <Path d={shape.d} fill={shape.fill} fillOpacity={shape.opacity} />
      </Svg>
    </Animated.View>
  );
}

/* ------------------------------------------------------------------ */
/*  School Line-Art Illustration (Splash Variant Only)                 */
/* ------------------------------------------------------------------ */

function SchoolIllustration({ screenW, screenH, reduceMotion, playIntro }) {
  const float = useSharedValue(0);
  const appear = useSharedValue(0);

  useEffect(() => {
    if (reduceMotion) {
      appear.value = 1;
      return;
    }

    appear.value = playIntro ? withDelay(450, withTiming(1, { duration: 1000 })) : 1;
    float.value = withRepeat(
      withTiming(1, { duration: 4200, easing: Easing.inOut(Easing.sin) }),
      -1,
      true,
    );
  }, [reduceMotion, playIntro, appear, float]);

  const animatedStyle = useAnimatedStyle(
    () => ({
      opacity: appear.value * 0.42,
      transform: [
        {
          translateY: interpolate(float.value, [0, 1], [0, -5]) + (1 - appear.value) * 16,
        },
      ],
    }),
    [appear, float],
  );

  const imgWidth = Math.min(screenW * 0.58, 260);
  const bottomOffset =
    Math.min((BOTTOM_VB_H / VB_W) * screenW, BOTTOM_VB_H * 1.35) * 0.32;

  return (
    <Animated.Image
      source={campus}
      resizeMode="contain"
      accessible={false}
      style={[
        {
          position: 'absolute',
          width: imgWidth,
          height: imgWidth * 0.62,
          right: screenW * 0.06,
          bottom: Math.max(bottomOffset, screenH * 0.045),
        },
        animatedStyle,
      ]}
    />
  );
}

/* ------------------------------------------------------------------ */
/*  Main Component                                                     */
/* ------------------------------------------------------------------ */

export function WaveBackdrop({ variant = 'auth' }) {
  const { width, height } = useWindowDimensions();
  const reduceMotion = useReducedMotion();
  const name = variant === 'app' ? 'auth' : variant === 'app2' ? 'compact' : variant;
  const cfg = VARIANTS[name] ?? VARIANTS.auth;

  const playIntro = useRef(!introPlayed).current;
  useEffect(() => {
    introPlayed = true;
  }, []);

  return (
    <View style={styles.root} pointerEvents="none" accessible={false}>
      {/* 1. Full-screen base gradient */}
      <Svg style={StyleSheet.absoluteFill} width="100%" height="100%">
        <Defs>
          <LinearGradient id="baseBg" x1="0" y1="0" x2="0" y2="1">
            {cfg.bgGradient.map((stop) => (
              <Stop key={stop.offset} offset={stop.offset} stopColor={stop.color} />
            ))}
          </LinearGradient>

          {/* Subtle left/right purple border shading seen in Figma light frames */}
          <LinearGradient id="sideGlow" x1="0" y1="0" x2="1" y2="0">
            <Stop offset="0%" stopColor="#8E67C7" stopOpacity="0.28" />
            <Stop offset="4%" stopColor="#8E67C7" stopOpacity="0" />
            <Stop offset="96%" stopColor="#8E67C7" stopOpacity="0" />
            <Stop offset="100%" stopColor="#8E67C7" stopOpacity="0.28" />
          </LinearGradient>
        </Defs>

        <Rect width="100%" height="100%" fill="url(#baseBg)" />
        {cfg.edgeVignette && <Rect width="100%" height="100%" fill="url(#sideGlow)" />}
      </Svg>

      {/* 2. Top waves */}
      {cfg.top.map((shape, index) => (
        <WaveLayer
          key={`top-${name}-${index}`}
          shape={shape}
          vbH={cfg.topVbH}
          screenW={width}
          edge="top"
          index={index}
          reduceMotion={reduceMotion}
          playIntro={playIntro}
        />
      ))}

      {/* 3. School building outline (sits behind bottom waves on Splash) */}
      {cfg.school && (
        <SchoolIllustration
          screenW={width}
          screenH={height}
          reduceMotion={reduceMotion}
          playIntro={playIntro}
        />
      )}

      {/* 4. Bottom waves */}
      {cfg.bottom.map((shape, index) => (
        <WaveLayer
          key={`bottom-${name}-${index}`}
          shape={shape}
          vbH={BOTTOM_VB_H}
          screenW={width}
          edge="bottom"
          index={index}
          reduceMotion={reduceMotion}
          playIntro={playIntro}
        />
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  // Absolute fill: the screen's own content is drawn on top by ScreenBackground.
  root: {
    position: 'absolute',
    top: 0,
    left: 0,
    right: 0,
    bottom: 0,
    overflow: 'hidden',
    backgroundColor: '#482980',
  },
  layer: {
    position: 'absolute',
  },
});
