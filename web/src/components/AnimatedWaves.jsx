import campus from '../assets/brand/school-campus.png';

/**
 * The sign-in backdrop: the mobile app's own artwork, rebuilt as vectors.
 *
 * It follows the original splash reference rather than an approximation: a deep
 * purple field, two pale bands sweeping across the top with their crest near the
 * middle, the campus line drawing above the foot, and three wave layers along
 * the bottom edge (pale, deep, pale) with hairline highlights.
 *
 * The top and bottom are separate SVGs so each stays anchored to its own edge
 * when the pane is wide and short (a laptop) or narrow and tall. The motion is
 * slow, transform/opacity only, and the whole layer is aria-hidden and
 * pointer-events:none. It freezes under prefers-reduced-motion.
 */

const WAVES = [
  {
    className: 'wave wave-back',
    d: 'M-20 8 C 60 16, 130 50, 195 56 C 260 50, 330 32, 410 24 L 410 210 L -20 210 Z',
    fill: '#c9a3e6',
  },
  {
    className: 'wave wave-mid',
    d: 'M-20 72 C 60 80, 130 102, 195 104 C 260 98, 330 80, 410 66 L 410 210 L -20 210 Z',
    fill: '#8f5fc4',
  },
  {
    className: 'wave wave-front',
    d: 'M-20 118 C 60 124, 130 136, 195 138 C 260 134, 330 122, 410 112 L 410 210 L -20 210 Z',
    fill: '#c9a3e6',
    opacity: 0.9,
  },
];

export default function AnimatedWaves() {
  return (
    <div className="login-waves" aria-hidden="true">
      <span className="wave-field" />

      <svg
        className="wave-top"
        viewBox="0 0 390 240"
        preserveAspectRatio="none"
        focusable="false"
      >
        <path
          d="M-20 118 C 60 74, 130 56, 195 54 C 260 56, 330 84, 410 108 L 410 150 C 330 126, 260 98, 195 96 C 130 98, 60 116, -20 160 Z"
          fill="#a98acd"
          opacity="0.34"
        />
        <path
          d="M-20 152 C 60 108, 130 90, 195 88 C 260 90, 330 118, 410 142 L 410 170 C 330 146, 260 118, 195 116 C 130 118, 60 136, -20 180 Z"
          fill="#b79ad8"
          opacity="0.22"
        />
        <path
          className="arc-hair"
          d="M-20 118 C 60 74, 130 56, 195 54 C 260 56, 330 84, 410 108"
          stroke="#cbb0ea"
          strokeOpacity="0.38"
          strokeWidth="2"
          fill="none"
        />
      </svg>

      {/* The campus line drawing, in the pale line colour of the reference. It
          sits behind the waves, so their crests cross its base. */}
      <span
        className="wave-campus"
        style={{ maskImage: `url(${campus})`, WebkitMaskImage: `url(${campus})` }}
      />

      <svg
        className="wave-bottom"
        viewBox="0 0 390 200"
        preserveAspectRatio="none"
        focusable="false"
      >
        {WAVES.map((wave) => (
          <path
            key={wave.className}
            className={wave.className}
            d={wave.d}
            fill={wave.fill}
            opacity={wave.opacity}
          />
        ))}
        <path
          className="wave-hair"
          d="M-20 8 C 60 16, 130 50, 195 56 C 260 50, 330 32, 410 24"
          stroke="#e2c6f5"
          strokeOpacity="0.5"
          strokeWidth="2"
          fill="none"
        />
        <path
          className="wave-hair"
          d="M-20 72 C 60 80, 130 102, 195 104 C 260 98, 330 80, 410 66"
          stroke="#c79bea"
          strokeOpacity="0.35"
          strokeWidth="2"
          fill="none"
        />
      </svg>

      {/* Soft light, so the flat purple does not look printed. */}
      <span className="glow glow-one" />
      <span className="glow glow-two" />
    </div>
  );
}
