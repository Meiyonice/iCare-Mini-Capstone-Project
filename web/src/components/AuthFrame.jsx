import logoPale from '../assets/brand/logo-pale.png';
import logoPurple from '../assets/brand/logo-purple.png';
import AnimatedWaves from './AnimatedWaves';

const DEFAULT_HIGHLIGHTS = [
  {
    title: 'Verified recovery',
    body: 'Reset links only go to an email you have confirmed.',
    icon: (
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6">
        <path d="M12 3.6 5.2 6.3v5.4c0 4 2.9 7.4 6.8 8.7 3.9-1.3 6.8-4.7 6.8-8.7V6.3Z" strokeLinejoin="round" />
        <path d="m9.3 12.1 2 2 3.5-3.7" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
    ),
  },
];

/**
 * The split authentication layout: the branded pane on the left, the form on
 * the right. Sign-in, forgot password and reset password all use it, so the
 * three screens cannot drift apart.
 *
 * `highlights` and `pitch` let the sign-in page say more than a recovery page
 * without copying the artwork markup; `onSubmit` turns the right-hand column
 * into a form element instead of a plain container.
 */
export default function AuthFrame({
  title,
  subtitle,
  children,
  footer,
  highlights = DEFAULT_HIGHLIGHTS,
  pitch = {
    title: 'A safer way to speak up.',
    body: 'iCare brings student concerns to the people who can act on them, with anonymity intact and every step on record.',
  },
  onSubmit,
}) {
  const Column = onSubmit ? 'form' : 'div';

  return (
    <div className="login-shell">
      <section className="login-art">
        <AnimatedWaves />
        <div className="login-brand">
          <img src={logoPale} alt="" />
          <div>
            <strong>iCare</strong>
            <span>You Share, I Care</span>
          </div>
        </div>

        <div className="login-pitch">
          <h2>{pitch.title}</h2>
          <p>{pitch.body}</p>
          <ul className="login-points">
            {highlights.map((item) => (
              <li key={item.title}>
                <span className="login-point-icon" aria-hidden="true">
                  {item.icon}
                </span>
                <span>
                  <strong>{item.title}</strong>
                  {item.body}
                </span>
              </li>
            ))}
          </ul>
        </div>
      </section>

      <section className="login-form">
        <Column className="login-form-inner" onSubmit={onSubmit}>
          <div className="login-mini-brand">
            <img className="brand-on-light" src={logoPurple} alt="" />
            <img className="brand-on-dark" src={logoPale} alt="" />
            <strong>iCare</strong>
          </div>

          <h1>{title}</h1>
          {subtitle ? <p className="sub">{subtitle}</p> : null}
          {children}
          {footer ? (
            <>
              <div className="login-divider" aria-hidden="true" />
              {footer}
            </>
          ) : null}
        </Column>
      </section>
    </div>
  );
}
