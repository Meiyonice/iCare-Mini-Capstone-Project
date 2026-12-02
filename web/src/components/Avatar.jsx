const TONES = [
  '#5c3598',
  '#7c58b8',
  '#4c2d77',
  '#2f6f5a',
  '#a9691f',
  '#2d5590',
];

function initials(name = '') {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return '?';
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
}

export default function Avatar({ user, size = 38, className = '' }) {
  const name = user?.full_name || user?.username || '';
  const tone = TONES[(name.charCodeAt(0) || 0) % TONES.length];
  return (
    <span
      className={`avatar ${className}`}
      style={{ width: size, height: size, background: tone, fontSize: Math.round(size * 0.38) }}
      title={name}
    >
      {user?.avatar_url ? (
        <img src={user.avatar_url} alt="" />
      ) : (
        <span aria-hidden>{initials(name)}</span>
      )}
    </span>
  );
}
