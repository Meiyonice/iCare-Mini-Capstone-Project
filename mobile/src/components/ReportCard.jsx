import { Ionicons } from '@expo/vector-icons';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { categoryIcon, formatDate } from '../lib/format';
import { colors, fonts, radii, shadow, spacing } from '../theme/tokens';
import { StatusPill } from './ui';

export default function ReportCard({ report, onPress }) {
  return (
    <Pressable
      onPress={onPress}
      style={({ pressed }) => [styles.card, pressed && styles.pressed]}
      accessibilityRole="button"
      accessibilityLabel={`Report ${report.reference}, ${report.status_label}`}
    >
      <View style={styles.iconWrap}>
        <Ionicons
          name={categoryIcon(report.categories?.[0]?.icon)}
          size={22}
          color={colors.brand700}
        />
      </View>

      <View style={styles.body}>
        <View style={styles.titleRow}>
          <Text style={styles.title} numberOfLines={1}>
            Report {report.reference}
          </Text>
          <StatusPill status={report.status} label={report.status_label} compact />
        </View>
        {report.title ? (
          <Text style={styles.headline} numberOfLines={1}>
            {report.title}
          </Text>
        ) : null}
        <Text style={styles.date}>{formatDate(report.created_at)}</Text>
      </View>

      <Ionicons name="chevron-forward" size={18} color={colors.brand700} />
    </Pressable>
  );
}

const styles = StyleSheet.create({
  card: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: colors.surface,
    borderRadius: radii.card,
    padding: spacing.lg,
    marginBottom: spacing.md,
    gap: spacing.md,
    ...shadow.card,
  },
  pressed: { opacity: 0.85 },
  iconWrap: {
    width: 44,
    height: 44,
    borderRadius: 22,
    backgroundColor: colors.lav100,
    alignItems: 'center',
    justifyContent: 'center',
  },
  body: { flex: 1 },
  titleRow: { flexDirection: 'row', alignItems: 'center', gap: 8, flexWrap: 'wrap' },
  headline: {
    marginTop: 2,
    fontSize: 13,
    fontFamily: fonts.medium,
    color: colors.textSecondary,
  },
  title: {
    fontSize: 15,
    fontFamily: fonts.semi,
    color: colors.textPrimary,
  },
  date: {
    marginTop: 2,
    fontSize: 13,
    fontFamily: fonts.regular,
    color: colors.textMuted,
  },
});
