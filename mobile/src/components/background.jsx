import { useEffect, useId, useState } from 'react';
import {
  Animated,
  Dimensions,
  Easing,
  StyleSheet,
  useWindowDimensions,
  View,
} from 'react-native';
import { useReducedMotion } from 'react-native-reanimated';
import Svg, {
  ClipPath,
  Defs,
  LinearGradient,
  Path,
  Rect,
  Stop,
} from 'react-native-svg';

import campus from '../../assets/brand/school-campus.png';

/**
 * The shared, code-drawn screen background.
 *
 * Usage: `<ScreenBackground variant="auth">` in components/ui.jsx wraps any
 * screen. The looks are:
 *   splash  — the dark launch field, the pale ribbon across the top, the school
 *             drawing and the pale waves at the foot;
 *   auth    — the deep dark arch at the top that steps into the lavender field
 *             (welcome, sign-in, verification, create account, home);
 *   compact — the same arch, compressed at the top (lists, forms, reports).
 * `hero` is an alias of `auth`; the older `app`/`app2` names alias `compact`.
 *
 * Every curve below was measured off the supplied 390 x 780 reference frames,
 * point by point, not eyeballed. In particular the top artwork is NOT a single
 * band: it is a twisted ribbon made of two faces — a dark face (#5A3597) and a
 * light face (#906DBE) — that cross each other just right of centre. Drawing
 * only the light face (as the earlier version did) is what made the top look
 * unbalanced; the dark face is what gives the band its fold.
 *
 * The compact screens are the same top art compressed to 38% of its height,
 * which is how the reference frames relate to each other. The foot waves and
 * the light field gradient are full height on every screen.
 */

const VB_W = 390;
const VB_H = 780;

/* ------------------------------------------------------------------ */
/*  Top artwork — the light face of the twisted ribbon                 */
/* ------------------------------------------------------------------ */

const RIBBON_TOP = [
  [0, 142], [20, 128], [40, 115], [60, 103], [80, 93], [100, 84],
  [120, 78], [140, 73], [160, 70], [180, 68], [200, 68], [220, 69],
  [240, 72], [260, 74], [280, 78], [300, 82], [320, 86], [340, 90],
  [360, 94], [380, 98], [390, 99],
];

const RIBBON_BOTTOM = [
  [0, 190], [20, 176], [40, 161], [60, 148], [80, 135], [100, 123],
  [120, 112], [140, 103], [160, 95], [180, 88], [200, 84], [220, 80],
  [240, 79], [260, 80], [280, 82], [300, 87], [320, 95], [340, 104],
  [360, 115], [380, 128], [390, 134],
];

/* The light face is itself two faces of the same twist. Measured off the
   references, the band is bright #906DBE across the left and in the low-right
   wedge, while a duller #8B69B7 panel covers the fold from x ~ 266 to x ~ 378.
   That panel sits above a crease that runs just under y = 100 on the right and
   dives down to the band's lower edge at its left end. Painting the band one
   flat tone is what made the top look slightly off. */
const DULL_FACE = [
  [266, -20], [390, -20], [390, 97.7], [380, 97.7], [370, 98.9],
  [355, 99.5], [335, 99.6], [332, 210], [278, 210], [274, 80.6],
  [266, 75.4],
];

/* The splash frame tints the light face differently from the auth frame: the
   band is the dull #8B6AB7 except where it catches the light (#906DBE) — along
   its upper edge on the left, across the crossing at the fold, and in the
   low-right wedge. The upper highlight is one continuous wedge: 8px thick at
   the frame edge, 20px around x = 50, tapering to 2px by x = 200 before it
   widens again through the fold. Modelling it as a single crease (rather than
   separate patches) keeps the bright/dull boundary a smooth line with no notch
   where the fold starts. */
const SPLASH_EDGE_TOP = [
  [0, 142], [20, 128], [40, 115], [60, 103], [80, 93], [100, 84],
  [120, 78], [140, 73], [160, 70], [180, 68], [200, 68], [220, 69],
  [240, 72], [260, 74], [268, 75.4],
];

const SPLASH_EDGE_BOTTOM = [
  [0, 150], [20, 144], [40, 135], [60, 123], [80, 111], [100, 99],
  [120, 90], [140, 82], [160, 76], [180, 71], [200, 70], [220, 72],
  [240, 77], [260, 82], [268, 87],
];

const SPLASH_WEDGE = [
  [332, 100.2], [335, 99.6], [355, 99.5], [370, 98.9], [380, 97.7],
  [390, 97.7], [390, 210], [332, 210],
];

/* The dark face of the same ribbon. It sits above the light face on the
   left of the fold and below it on the right, with a sharp fin where the two
   faces cross (x ~ 250-260). The light face is painted on top, so the parts
   of this band hidden behind it never show. */
const SHADOW_TOP = [
  [0, 120], [20, 112], [40, 104], [60, 96], [80, 88], [100, 81],
  [120, 74], [140, 68], [160, 62], [180, 57], [200, 55], [220, 57],
  [240, 63], [250, 68], [260, 73], [270, 81], [280, 85], [300, 93],
  [320, 98], [340, 105], [360, 116], [380, 129], [390, 136],
];

const SHADOW_BOTTOM = [
  [0, 142], [20, 128], [40, 115], [60, 103], [80, 93], [100, 84],
  [120, 78], [140, 73], [160, 70], [180, 68], [200, 68], [220, 69],
  [240, 72], [250, 73], [254, 81], [260, 84], [270, 88], [280, 93],
  [300, 103], [320, 114], [340, 123], [360, 131], [380, 138], [390, 141],
];

/* Where the dark top cap ends and the lavender field begins. */
const BODY_TOP = [
  [0, 150], [20, 144], [40, 135], [60, 123], [80, 111], [100, 100],
  [120, 90], [140, 82], [160, 76], [180, 72], [200, 71], [220, 73],
  [240, 78], [260, 85], [280, 95], [300, 105], [320, 115], [340, 125],
  [360, 133], [380, 140], [390, 144],
];

/* ------------------------------------------------------------------ */
/*  Foot waves — three stacked fills (medium, light, deep)             */
/* ------------------------------------------------------------------ */

const MED_TOP = [
  [0, 626], [20, 632], [40, 641], [60, 655], [80, 673], [100, 693],
  [120, 710], [140, 726], [160, 738], [180, 744], [200, 748], [220, 749],
  [240, 748], [260, 745], [280, 740], [300, 733], [320, 725], [340, 717],
  [360, 709], [380, 702], [390, 699],
];

const LIGHT_TOP = [
  [0, 661], [20, 662], [40, 665], [60, 671], [80, 681], [100, 695],
  [120, 711], [140, 726], [160, 742], [180, 750], [200, 757], [220, 760],
  [240, 760], [260, 757], [280, 753], [300, 747], [320, 738], [340, 727],
  [360, 717], [380, 710], [390, 709],
];

const DEEP_TOP = [
  [0, 739], [20, 732], [40, 729], [60, 729], [80, 733], [100, 740],
  [120, 748], [140, 757], [160, 766], [180, 773], [200, 779], [220, 783],
  [240, 784], [260, 779], [280, 774], [300, 766], [320, 756], [340, 746],
  [360, 736], [380, 730], [390, 728],
];

/* ------------------------------------------------------------------ */
/*  Path helpers                                                       */
/* ------------------------------------------------------------------ */

// Smooth open curve through the points (Catmull-Rom as cubic Béziers).
function curve(points) {
  const p = points;
  let d = `M${p[0][0]} ${p[0][1]}`;
  for (let i = 0; i < p.length - 1; i += 1) {
    const p0 = p[i - 1] || p[i];
    const p1 = p[i];
    const p2 = p[i + 1];
    const p3 = p[i + 2] || p[i + 1];
    const c1x = p1[0] + (p2[0] - p0[0]) / 6;
    const c1y = p1[1] + (p2[1] - p0[1]) / 6;
    const c2x = p2[0] - (p3[0] - p1[0]) / 6;
    const c2y = p2[1] - (p3[1] - p1[1]) / 6;
    d +=
      ` C${c1x.toFixed(2)} ${c1y.toFixed(2)}` +
      ` ${c2x.toFixed(2)} ${c2y.toFixed(2)}` +
      ` ${p2[0]} ${p2[1]}`;
  }
  return d;
}

// The band between an upper and a lower curve (one ribbon face).
function bandPath(upper, lower) {
  const rev = lower.slice().reverse();
  const rest = curve(rev).slice(curve(rev).indexOf('C'));
  return `${curve(upper)} L${rev[0][0]} ${rev[0][1]} ${rest} Z`;
}

// The area above a curve, closed off the top edge (the dark cap / clip).
function fillUp(lower, top = -20) {
  const start = lower[0][0];
  const end = lower[lower.length - 1][0];
  return `${curve(lower)} L${end} ${top} L${start} ${top} Z`;
}

// The area below a curve, closed off the bottom edge (a foot wave).
function fillDown(upper, bottom = VB_H + 20) {
  const start = upper[0][0];
  const end = upper[upper.length - 1][0];
  return `${curve(upper)} L${end} ${bottom} L${start} ${bottom} Z`;
}

const scaleTop = (points, factor) => points.map(([x, y]) => [x, y * factor]);

const medPath = fillDown(MED_TOP);
const lightPath = fillDown(LIGHT_TOP);
const deepPath = fillDown(DEEP_TOP);

/* ------------------------------------------------------------------ */
/*  Main component                                                     */
/* ------------------------------------------------------------------ */

export function WaveBackdrop({ variant = 'auth' }) {
  const { width, height } = useWindowDimensions();
  // The artwork is measured against the screen, not the window. On Android the
  // window shrinks when the keyboard opens (softwareKeyboardLayoutMode:
  // "resize"); sizing the drawing from it made the waves squash and the whole
  // background jump. A frozen screen height keeps the art still, and the part
  // behind the keyboard is simply covered.
  const [firstHeight] = useState(height);
  // The artwork is drawn to the whole display, not to the window. The window
  // can stop above the phone's navigation bar, which left a plain lavender
  // strip below the waves on every screen. The display height never changes,
  // so this also keeps the art still when the keyboard opens.
  const [screenHeight] = useState(() => {
    const screen = Dimensions.get('screen');
    return Number.isFinite(screen?.height) ? screen.height : 0;
  });
  const artHeight = Math.max(height, firstHeight || 0, screenHeight);

  // The launch screen keeps moving: the foot waves sway a little and the school
  // drawing lifts very slowly, so the brand moment is alive rather than a still
  // picture. Both run on the native thread (transform only), and the movement
  // is under 20 points, so it can never show an edge of the artwork.
  const reduceMotion = useReducedMotion();
  const [sway] = useState(() => new Animated.Value(0));
  const [lift] = useState(() => new Animated.Value(0));
  const isSplashVariant = variant === 'splash';

  useEffect(() => {
    if (!isSplashVariant || reduceMotion) return undefined;
    const drift = (value, to, duration, delay) =>
      Animated.loop(
        Animated.sequence([
          Animated.delay(delay),
          Animated.timing(value, {
            toValue: to,
            duration,
            easing: Easing.inOut(Easing.sin),
            useNativeDriver: true,
          }),
          Animated.timing(value, {
            toValue: 0,
            duration,
            easing: Easing.inOut(Easing.sin),
            useNativeDriver: true,
          }),
        ]),
      );
    const waves = drift(sway, 1, 7000, 0);
    const school = drift(lift, 1, 5200, 900);
    waves.start();
    school.start();
    return () => {
      waves.stop();
      school.stop();
    };
  }, [isSplashVariant, lift, reduceMotion, sway]);

  const waveDrift = isSplashVariant
    ? {
        transform: [
          { translateX: sway.interpolate({ inputRange: [0, 1], outputRange: [0, -14] }) },
          { translateY: sway.interpolate({ inputRange: [0, 1], outputRange: [0, 6] }) },
        ],
      }
    : null;
  const schoolDrift = isSplashVariant
    ? { transform: [{ translateY: lift.interpolate({ inputRange: [0, 1], outputRange: [0, -7] }) }] }
    : null;
  // SVG ids are document-global. During a screen transition both the outgoing
  // and incoming background are mounted, so shared ids let one screen's defs
  // paint the other (a visible band or stale fill). Make every instance unique.
  const uid = useId().replace(/[^a-zA-Z0-9_-]/g, '');
  const fieldId = `${uid}-field`;
  const lightFaceId = `${uid}-lightFace`;
  const aboveBodyId = `${uid}-aboveBody`;
  const belowBodyId = `${uid}-belowBody`;

  const name =
    variant === 'splash'
      ? 'splash'
      : variant === 'compact' || variant === 'app2'
        ? 'compact'
        : 'auth';
  const isSplash = name === 'splash';
  const compressed = name === 'compact';

  // The compact screens are the same top art at 38% height. The foot waves
  // and the field gradient are not compressed.
  const topFactor = compressed ? 0.38 : 1;
  const bodyTop = scaleTop(BODY_TOP, topFactor);

  // On the splash frame the dark face ends on its own measured lower edge.
  // On the light frames the body clip cuts it, so its bottom is pushed just
  // past the body edge; otherwise its real bottom leaves a 1-2px sliver of the
  // dark cap (#512D8C) between the ribbon and the field, which reads as a seam.
  const darkBottom = isSplash
    ? scaleTop(SHADOW_BOTTOM, topFactor)
    : bodyTop.map(([x, y]) => [x, y + 8]);
  const darkPath = bandPath(scaleTop(SHADOW_TOP, topFactor), darkBottom);
  const lightPathTop = bandPath(
    scaleTop(RIBBON_TOP, topFactor),
    scaleTop(RIBBON_BOTTOM, topFactor),
  );
  const polyPath = (points) =>
    `M${points
      .map(([x, y]) => `${x} ${(y * topFactor).toFixed(2)}`)
      .join(' L')} Z`;
  const dullPath = polyPath(DULL_FACE);
  const splashEdgePath = bandPath(
    scaleTop(SPLASH_EDGE_TOP, topFactor),
    scaleTop(SPLASH_EDGE_BOTTOM, topFactor),
  );
  const splashBrightPath = `${polyPath(SPLASH_WEDGE)} ${splashEdgePath}`;
  const bodyClip = fillUp(bodyTop);
  const bodyFill = fillDown(bodyTop);

  // The school drawing sits just above the foot waves, slightly right of
  // centre, as in the reference: content spans x 146-358, top 588, base 702.
  const schoolW = width * 0.5507;
  const schoolH = schoolW * (145 / 240);
  const schoolRight = width * 0.0795;
  const schoolBottom = artHeight * (73.9 / 780);

  return (
    <View
      style={[
        styles.root,
        { height: artHeight, backgroundColor: isSplash ? '#512D8C' : '#D3B4F0' },
      ]}
      pointerEvents="none"
      accessible={false}
    >
      {/* Field + top artwork, in one coordinate space. */}
      <Svg
        style={StyleSheet.absoluteFill}
        width="100%"
        height="100%"
        viewBox={`0 0 ${VB_W} ${VB_H}`}
        preserveAspectRatio="none"
      >
        <Defs>
          {isSplash ? (
            <LinearGradient id={fieldId} x1="0" y1="0" x2="0" y2="1">
              <Stop offset="0%" stopColor="#512D8C" />
              <Stop offset="26%" stopColor="#54318F" />
              <Stop offset="38%" stopColor="#563191" />
              <Stop offset="51%" stopColor="#5A3495" />
              <Stop offset="64%" stopColor="#5D3797" />
              <Stop offset="80%" stopColor="#623C9C" />
              <Stop offset="100%" stopColor="#6640A1" />
            </LinearGradient>
          ) : (
            <LinearGradient
              id={fieldId}
              x1="0"
              y1="0"
              x2="0"
              y2={VB_H}
              gradientUnits="userSpaceOnUse"
            >
              <Stop offset="0%" stopColor="#C9A9EA" />
              <Stop offset="3%" stopColor="#CBAAEB" />
              <Stop offset="5%" stopColor="#CCABEB" />
              <Stop offset="8%" stopColor="#CDADEC" />
              <Stop offset="10%" stopColor="#CEADED" />
              <Stop offset="13%" stopColor="#D0B0EE" />
              <Stop offset="15.5%" stopColor="#D1B2EE" />
              <Stop offset="19.2%" stopColor="#D3B4F0" />
              <Stop offset="23%" stopColor="#D5B7F1" />
              <Stop offset="28%" stopColor="#D8BAF3" />
              <Stop offset="33.3%" stopColor="#DABEF4" />
              <Stop offset="38.5%" stopColor="#DDC1F6" />
              <Stop offset="45%" stopColor="#E0C6F8" />
              <Stop offset="51%" stopColor="#E2C8F9" />
              <Stop offset="58%" stopColor="#DFC4F8" />
              <Stop offset="64%" stopColor="#DCC0F6" />
              <Stop offset="70.5%" stopColor="#D9BCF4" />
              <Stop offset="77%" stopColor="#D7B9F3" />
              <Stop offset="83%" stopColor="#D3B4F0" />
              <Stop offset="87%" stopColor="#D2B2F0" />
              <Stop offset="90%" stopColor="#D0B0EE" />
              <Stop offset="92.5%" stopColor="#CFAEED" />
              <Stop offset="95%" stopColor="#CEADED" />
              <Stop offset="100%" stopColor="#CCAAEB" />
            </LinearGradient>
          )}

          <ClipPath id={lightFaceId}>
            <Path d={lightPathTop} />
          </ClipPath>

          {!isSplash && (
            <>
              <ClipPath id={aboveBodyId}>
                <Path d={bodyClip} />
              </ClipPath>
              <ClipPath id={belowBodyId}>
                <Path d={bodyFill} />
              </ClipPath>
            </>
          )}
        </Defs>

        <Rect width={VB_W} height={VB_H} fill={`url(#${fieldId})`} />

        {/* Dark cap on the light screens; the twisted ribbon rides on it. */}
        {!isSplash && <Path d={bodyClip} fill="#512D8C" />}

        {/* Dark face of the ribbon first, then the light face on top; the
            light face is what hides the dark face at the fold. */}
        <Path
          d={darkPath}
          fill="#5A3597"
          clipPath={isSplash ? undefined : `url(#${aboveBodyId})`}
        />
        <Path
          d={lightPathTop}
          fill={isSplash ? '#8B6AB7' : '#906DBE'}
          clipPath={isSplash ? undefined : `url(#${aboveBodyId})`}
        />
        {isSplash ? (
          <Path d={splashBrightPath} fill="#906DBE" clipPath={`url(#${lightFaceId})`} />
        ) : (
          <Path d={dullPath} fill="#8B69B7" clipPath={`url(#${lightFaceId})`} />
        )}

        {/* The pale under-ribbon band is the part of the light ribbon that
            falls below the body edge. Because the ribbon's lower edge meets
            the body edge around x = 250, it tapers out on its own; drawing it
            only there keeps the right-hand fold from picking up a ledge. */}
        {!isSplash && (
          <Path
            d={lightPathTop}
            fill="#D9BCF4"
            fillOpacity={0.65}
            clipPath={`url(#${belowBodyId})`}
          />
        )}
      </Svg>

      {isSplash && (
        <Animated.Image
          source={campus}
          resizeMode="contain"
          accessible={false}
          style={[
            {
              position: 'absolute',
              width: schoolW,
              height: schoolH,
              right: schoolRight,
              bottom: schoolBottom,
            },
            schoolDrift,
          ]}
        />
      )}

      {/* Foot waves. Drawn over the school so the pale band crosses its base.
          The layer is a little wider and taller than the screen, so its slow
          sway never uncovers an edge. */}
      <Animated.View style={[styles.waveLayer, waveDrift]}>
        <Svg
          style={StyleSheet.absoluteFill}
          width="100%"
          height="100%"
          viewBox={`0 0 ${VB_W} ${VB_H}`}
          preserveAspectRatio="none"
        >
          <Path d={medPath} fill={isSplash ? '#7D52B5' : '#B58CDE'} />
          <Path d={lightPath} fill={isSplash ? '#CCA6EA' : '#D3AEEF'} />
          <Path d={deepPath} fill={isSplash ? '#9E75CD' : '#A177CF'} />
        </Svg>
      </Animated.View>
    </View>
  );
}

const styles = StyleSheet.create({
  root: {
    position: 'absolute',
    top: 0,
    left: 0,
    right: 0,
    // No bottom: the height above holds the artwork at its original size.
    overflow: 'hidden',
  },
  // Overscan for the sailing wave layer: the drift stays inside this margin.
  waveLayer: {
    position: 'absolute',
    top: -12,
    left: -24,
    right: -24,
    bottom: -12,
  },
});
