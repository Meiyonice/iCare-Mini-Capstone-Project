import { Ionicons } from '@expo/vector-icons';
import { useEffect, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { FALLBACK_POLICY, loadPasswordPolicy, missingRules } from '../lib/passwordPolicy';
import { colors, fonts, radii, spacing } from '../theme/tokens';

/**
 * The password checklist, shown under a new-password field.
 *
 * Each rule turns from a hollow dot to a tick as it is satisfied, so the form
 * agrees with the backend instead of only failing after a request. The rule
 * text comes from the API, so a policy change needs no app release.
 */
export default function PasswordChecklist({ value = '', showSummary = true }) {
  const [policy, setPolicy] = useState(FALLBACK_POLICY);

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

  return (
    <View style={styles.box}>
      {showSummary ? <Text style={styles.summary}>{policy.summary}</Text> : null}
      <View style={styles.list}>
        {policy.rules.map((rule) => {
          const met = Boolean(value) && !missing.includes(rule.id);
          return (
            <View key={rule.id} style={styles.row} accessibilityLabel={`${rule.label}: ${met ? 'met' : 'not met yet'}`}>
              <View style={[styles.mark, met && styles.markOn]}>
                {met ? <Ionicons name="checkmark" size={10} color={colors.white} /> : null}
              </View>
              <Text style={[styles.label, met && styles.labelOn]}>{rule.label}</Text>
            </View>
          );
        })}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  box: {
    marginTop: spacing.sm,
    paddingVertical: spacing.sm + 2,
    paddingHorizontal: spacing.md,
    borderRadius: radii.sm,
    backgroundColor: 'rgba(255,255,255,0.5)',
    gap: 6,
  },
  summary: {
    fontSize: 12,
    lineHeight: 17,
    fontFamily: fonts.regular,
    color: colors.textSecondary,
  },
  list: { gap: 4 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  mark: {
    width: 14,
    height: 14,
    borderRadius: 7,
    borderWidth: 1.4,
    borderColor: colors.lav400,
    alignItems: 'center',
    justifyContent: 'center',
  },
  markOn: { backgroundColor: colors.brand700, borderColor: colors.brand700 },
  label: { fontSize: 12, fontFamily: fonts.regular, color: colors.textMuted },
  labelOn: { color: colors.textSecondary },
});
