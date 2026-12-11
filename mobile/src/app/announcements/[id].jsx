import { useLocalSearchParams, useRouter } from 'expo-router';
import { useEffect, useState } from 'react';
import { ActivityIndicator, ScrollView, StyleSheet, Text, View } from 'react-native';

import { ScreenBackground, TopBar } from '../../components/ui';
import { api, errorMessage } from '../../lib/api';
import { formatDateTime } from '../../lib/format';
import { colors, fonts, radii, shadow, spacing } from '../../theme/tokens';

/**
 * One administrator announcement, opened from the Updates tab.
 *
 * The API returns it only when this student is in the announcement's audience,
 * so no audience check is repeated here.
 */
export default function AnnouncementScreen() {
  const { id } = useLocalSearchParams();
  const router = useRouter();
  const [item, setItem] = useState(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    (async () => {
      setLoading(true);
      const result = await api(`/api/announcements/${id}/`);
      if (!active) return;
      if (result.ok && result.data) setItem(result.data);
      else if (result.ok) setError('This announcement is no longer available.');
      else setError(errorMessage(result.data, 'This announcement is no longer available.'));
      setLoading(false);
    })();
    return () => {
      active = false;
    };
  }, [id]);

  const maintenance = item?.kind === 'maintenance';

  return (
    <ScreenBackground variant="compact">
      <TopBar title="Announcement" onBack={() => router.back()} />

      <ScrollView contentContainerStyle={styles.content} showsVerticalScrollIndicator={false}>
        {loading ? (
          <ActivityIndicator color={colors.brand700} style={{ marginTop: spacing.xxl }} />
        ) : error ? (
          <View style={styles.card}>
            <Text style={styles.error}>{error}</Text>
          </View>
        ) : (
          <View style={styles.card}>
            <Text style={styles.kind}>
              {maintenance ? 'Maintenance' : 'Announcement'}
            </Text>
            <Text style={styles.title}>{item.title}</Text>
            <Text style={styles.meta}>
              {/* School notices are published by the office, not by the person
                  who happened to press send. A staff member's name here read as
                  if the announcement came from them personally. */}
              From Admin · {formatDateTime(item.published_at || item.created_at)}
            </Text>

            {maintenance ? (
              <View style={styles.window}>
                <Text style={styles.windowLine}>
                  Starts:{' '}
                  {item.maintenance_start
                    ? formatDateTime(item.maintenance_start)
                    : 'Not specified'}
                </Text>
                <Text style={styles.windowLine}>
                  Expected to finish:{' '}
                  {item.maintenance_expected_end
                    ? formatDateTime(item.maintenance_expected_end)
                    : 'Not provided'}
                </Text>
                <Text style={styles.windowLine}>
                  Affected services: {item.affected_services || 'iCare'}
                </Text>
              </View>
            ) : null}

            <Text style={styles.body}>{item.body}</Text>

            {maintenance ? (
              <Text style={styles.footnote}>
                Times are estimates and may change. This notice stays in your messages so you
                can come back to it.
              </Text>
            ) : null}
          </View>
        )}
      </ScrollView>
    </ScreenBackground>
  );
}

const styles = StyleSheet.create({
  content: {
    paddingHorizontal: spacing.xl,
    paddingBottom: spacing.xxxl,
  },
  card: {
    backgroundColor: colors.surface,
    borderRadius: radii.card,
    padding: spacing.xl,
    ...shadow.card,
  },
  kind: {
    fontSize: 11,
    fontFamily: fonts.semi,
    letterSpacing: 0.6,
    textTransform: 'uppercase',
    color: colors.brand700,
  },
  title: {
    marginTop: spacing.sm,
    fontSize: 21,
    fontFamily: fonts.bold,
    color: colors.textPrimary,
  },
  meta: {
    marginTop: spacing.xs,
    fontSize: 12,
    fontFamily: fonts.regular,
    color: colors.textMuted,
  },
  window: {
    marginTop: spacing.lg,
    backgroundColor: colors.lav100,
    borderRadius: radii.sm,
    padding: spacing.md,
    gap: 3,
  },
  windowLine: {
    fontSize: 13,
    fontFamily: fonts.regular,
    color: colors.textSecondary,
  },
  body: {
    marginTop: spacing.lg,
    fontSize: 15,
    lineHeight: 23,
    fontFamily: fonts.regular,
    color: colors.textPrimary,
  },
  footnote: {
    marginTop: spacing.lg,
    fontSize: 11,
    lineHeight: 17,
    fontFamily: fonts.regular,
    color: colors.textMuted,
  },
  error: {
    fontSize: 14,
    lineHeight: 21,
    fontFamily: fonts.regular,
    color: colors.danger,
  },
});
