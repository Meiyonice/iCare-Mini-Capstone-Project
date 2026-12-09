import { useState } from 'react';

import Icon from './Icon';

/**
 * A password input with the same show/hide control as the sign-in page.
 *
 * Every password field keeps its own visibility state, so revealing the
 * current password never exposes the new one (or the confirmation) too.
 */
export default function PasswordField({
  id,
  label,
  value,
  onChange,
  autoComplete = 'current-password',
  minLength,
  required = false,
  placeholder,
  className = 'field',
  children,
}) {
  const [visible, setVisible] = useState(false);

  return (
    <div className={className}>
      <label htmlFor={id}>{label}</label>
      <div className="password-input">
        <input
          id={id}
          className="input"
          type={visible ? 'text' : 'password'}
          value={value}
          onChange={onChange}
          autoComplete={autoComplete}
          minLength={minLength}
          required={required}
          placeholder={placeholder}
        />
        <button
          type="button"
          className="password-toggle"
          onClick={() => setVisible((current) => !current)}
          aria-label={visible ? 'Hide password' : 'Show password'}
          title={visible ? 'Hide password' : 'Show password'}
        >
          <Icon name={visible ? 'eye-off' : 'eye'} size={18} />
        </button>
      </div>
      {children}
    </div>
  );
}
