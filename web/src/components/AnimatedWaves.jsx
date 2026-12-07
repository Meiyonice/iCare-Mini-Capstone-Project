/**
 * The sign-in backdrop: a code-drawn copy of the original iCare artwork.
 *
 * The original PNG was a deep purple field with a pale arc sweeping across the
 * upper third, a soft lavender band tucked into the top-left corner and two
 * overlapping waves along the bottom edge. Everything here is the same
 * composition rebuilt from SVG paths so it scales with the panel and the theme
 * needs no artwork — the geometry is matched to the source, not merely the
 * colours.
 *
 * The motion is deliberately slow (18–30s), transform/opacity only, and the
 * whole layer is aria-hidden and pointer-events:none. It freezes under
 * prefers-reduced-motion.
 */

const WAVES = [
  {
    // Back wave: the lighter violet swell that starts at the left edge.
    className: 'wave wave-back',
    d: 'M-40 812 C 120 748, 250 838, 400 848 C 500 855, 560 842, 680 806 L680 1040 L-40 1040 Z',
  },
  {
    // Front wave: deeper, with its crest sitting lower and further right.
    className: 'wave wave-mid',
    d: 'M-40 902 C 130 856, 260 932, 420 944 C 520 951, 590 930, 680 900 L680 1040 L-40 1040 Z',
  },
];

export default function AnimatedWaves() {
  return (
    <div className="login-waves" aria-hidden="true">
      {/* Deep purple field, very slightly lighter toward the arc. */}
      <span className="wave-field" />

      {/* Pale lavender band folded into the top-left corner. */}
      <span className="wave-corner" />

      {/* The big arc across the upper third, plus its hairline highlight. */}
      <svg
        className="wave-stage"
        viewBox="0 0 600 1000"
        preserveAspectRatio="xMidYMin slice"
        focusable="false"
      >
        <defs>
          <linearGradient id="icare-arc" x1="0" y1="0" x2="1" y2="0.4">
            <stop offset="0" stopColor="#b9a0ea" stopOpacity="0.85" />
            <stop offset="0.45" stopColor="#d3bff4" stopOpacity="0.95" />
            <stop offset="1" stopColor="#a381d8" stopOpacity="0.7" />
          </linearGradient>
          <linearGradient id="icare-wave-a" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor="#a880da" />
            <stop offset="1" stopColor="#9469cd" />
          </linearGradient>
          <linearGradient id="icare-wave-b" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor="#7c50b8" />
            <stop offset="1" stopColor="#5a2d92" />
          </linearGradient>
        </defs>

        {/* Wide arc: starts off the left edge, crests near a third of the way
            across, then runs out to the right. */}
        <path
          className="arc"
          d="M-60 268 C 90 190, 210 128, 330 132 C 440 136, 540 190, 660 268"
          stroke="url(#icare-arc)"
          strokeWidth="54"
          strokeLinecap="round"
          fill="none"
        />
        <path
          className="arc-hair"
          d="M-60 236 C 90 158, 210 96, 330 100 C 440 104, 540 158, 660 236"
          stroke="#e5d8fb"
          strokeOpacity="0.42"
          strokeWidth="2"
          fill="none"
        />

        {WAVES.map((wave, index) => (
          <path
            key={wave.className}
            className={wave.className}
            d={wave.d}
            fill={index === 0 ? 'url(#icare-wave-a)' : 'url(#icare-wave-b)'}
          />
        ))}

        {/* Hairline highlight riding each crest, as in the original. */}
        <path
          className="wave-hair"
          d="M-40 812 C 120 748, 250 838, 400 848 C 500 855, 560 842, 680 806"
          stroke="#d8c6f6"
          strokeOpacity="0.5"
          strokeWidth="2"
          fill="none"
        />
        <path
          className="wave-hair"
          d="M-40 902 C 130 856, 260 932, 420 944 C 520 951, 590 930, 680 900"
          stroke="#c7aeee"
          strokeOpacity="0.38"
          strokeWidth="2.5"
          fill="none"
        />
      </svg>

      {/* Soft light, so the flat purple does not look printed. */}
      <span className="glow glow-one" />
      <span className="glow glow-two" />
    </div>
  );
}
