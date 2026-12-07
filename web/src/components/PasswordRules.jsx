import { useEffect, useState } from 'react';

import { loadPasswordPolicy, missingRules } from '../lib/passwordPolicy';
import Icon from './Icon';

/**
 * The password checklist, shown under a new-password field.
 *
 * Each rule turns from a hollow dot to a tick as it is satisfied, so the form
 * agrees with the backend instead of only failing after a request. The rules
 * come from /api/auth/password-policy/ so a policy change does not require a
 * frontend release.
 */
export default function PasswordRules({ value = '', showTitle = true }) {
  const [policy, setPolicy] = useState(null);

  useEffect(() => {
    let mounted = true;
    loadPasswordPolicy().then((data) => {
      if (mounted) setPolicy(data);
    });
    return () => {
      mounted = false;
    };
  }, []);

  const missing = missingRules(value);
  const rules = policy?.rules || [];

  return (
    <div className="password-rules" aria-live="polite">
      {showTitle ? (
        <p className="password-rules-title">
          {policy?.summary || 'Use at least 12 characters with a mix of letters, a number and a symbol.'}
        </p>
      ) : null}
      <ul>
        {rules.map((rule) => {
          const met = !missing.includes(rule.id) && Boolean(value);
          return (
            <li key={rule.id} className={met ? 'met' : ''}>
              <span className="password-rule-mark" aria-hidden>
                {met ? <Icon name="check" size={11} /> : null}
              </span>
              <span>{rule.label}</span>
              <span className="sr-only">{met ? ' — met' : ' — not met yet'}</span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
