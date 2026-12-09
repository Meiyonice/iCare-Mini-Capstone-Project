import { Ionicons } from '@expo/vector-icons';
import { useFocusEffect, useRouter } from 'expo-router';
import { useCallback, useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';

import ReportCard from '../../components/ReportCard';
import { EmptyState, ScreenBackground, SectionHeader } from '../../components/ui';
import { api } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { colors, fonts, layout, radii, shadow, spacing } from '../../theme/tokens';

export default function HomeScreen() {
  const router = useRouter();
  const { user, refreshUser } = useAuth();
  const [reports, setReports] = useState([]);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    const result = await api('/api/reports/?ordering=-created_at');
    if (result.ok) setReports(result.data.results.slice(0, 2));
    setLoading(false);
    refreshUser();
  }, [refreshUser]);

  useFocusEffect(
    useCallback(() => {
      load();
    }, [load]),
  );

  const firstName = (user?.full_name || user?.username || 'there').split(' ')[0];
  const unread = user?.unread_notifications || 0;

  return (
    // The greeting is white, so it needs the deeper cap of the hero look.
    <ScreenBackground variant="hero">
      <ScrollView contentContainerStyle={styles.content} showsVerticalScrollIndicator={false}>
        <View style={styles.hero}>
          <View style={styles.heroTop}>
            <Text style={styles.greeting}>Hello, {firstName}!</Text>
            <Pressable
              style={styles.bell}
              onPress={() => router.push('/(tabs)/messages')}
              accessibilityLabel={`Notifications${unread ? `, ${unread} unread` : ''}`}
            >
              <Ionicons name="notifications-outline" size={20} color={colors.white} />
              {unread > 0 ? <View style={styles.bellDot} /> : null}
            </Pressable>
          </View>
          <Text style={styles.heroSub}>You&apos;re not alone. We&apos;re here to listen.</Text>
        </View>

        <View style={styles.body}>
          <Pressable
            style={({ pressed }) => [styles.submitCard, pressed && { opacity: 0.92 }]}
            onPress={() => router.push('/submit')}
            accessibilityRole="button"
          >
            <Ionicons name="send-outline" size={24} color={colors.white} />
            <Text style={styles.submitLabel}>Submit a Concern</Text>
            <Ionicons name="chevron-forward" size={20} color={colors.white} />
          </Pressable>

          <SectionHeader
            title="Your Reports"
            actionLabel="See All →"
            onAction={() => router.push('/(tabs)/my-reports')}
          />

          {loading ? (
            <ActivityIndicator color={colors.brand700} style={{ marginVertical: spacing.xl }} />
          ) : reports.length === 0 ? (
            <EmptyState
              icon="shield-checkmark-outline"
              title="No reports yet"
              message="Anything you share here stays between you and the people who can help."
            />
          ) : (
            reports.map((report) => (
              <ReportCard
                key={report.id}
                report={report}
                onPress={() => router.push(`/reports/${report.id}`)}
              />
            ))
          )}

          <View style={styles.safety}>
            <Ionicons name="shield-checkmark-outline" size={22} color={colors.brand700} />
            <Text style={styles.safetyText}>
              You can always reach out.{'\n'}Your safety matters.
            </Text>
            <Ionicons name="heart-outline" size={22} color={colors.brand700} />
          </View>
        </View>
      </ScrollView>
    </ScreenBackground>
  );
}

const styles = StyleSheet.create({
  content: { paddingBottom: layout.tabBarHeight + spacing.lg },
  // No container: the greeting sits straight on the artwork's purple band.
  // Pushed down so the tagline clears the band on both sides.
  hero: {
    paddingHorizontal: spacing.xl,
    paddingTop: 72,
    paddingBottom: spacing.sm,
  },
  heroTop: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  greeting: { fontSize: 26, fontFamily: fonts.bold, color: colors.white },
  bell: {
    width: 40,
    height: 40,
    borderRadius: 20,
    backgroundColor: 'rgba(255,255,255,0.16)',
    alignItems: 'center',
    justifyContent: 'center',
  },
  bellDot: {
    position: 'absolute',
    top: 9,
    right: 10,
    width: 8,
    height: 8,
    borderRadius: 4,
    backgroundColor: '#FF7A7A',
  },
  // Tight to the greeting; both are lowered to clear the band.
  // Light text: the deeper hero cap puts this line on the dark field too.
  heroSub: {
    marginTop: spacing.sm,
    fontSize: 15,
    fontFamily: fonts.medium,
    color: colors.lav100,
  },
  body: { paddingHorizontal: spacing.xl, paddingTop: spacing.md },
  submitCard: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    backgroundColor: colors.brand700,
    borderRadius: radii.card,
    paddingHorizontal: spacing.xl,
    paddingVertical: spacing.xxl,
    marginBottom: spacing.xxl,
    ...shadow.card,
  },
  submitLabel: { flex: 1, color: colors.white, fontSize: 17, fontFamily: fonts.semi },
  safety: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    backgroundColor: 'rgba(255,255,255,0.45)',
    borderRadius: radii.card,
    padding: spacing.lg,
    marginTop: spacing.md,
  },
  safetyText: {
    flex: 1,
    fontSize: 13,
    fontFamily: fonts.regular,
    color: colors.textSecondary,
    lineHeight: 19,
  },
});
