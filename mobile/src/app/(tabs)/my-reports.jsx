import { useFocusEffect, useRouter } from 'expo-router';
import { useCallback, useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';

import ReportCard from '../../components/ReportCard';
import { EmptyState, ErrorBanner, ScreenBackground } from '../../components/ui';
import { api, errorMessage } from '../../lib/api';
import { colors, fonts, layout, radii, spacing } from '../../theme/tokens';

// The API filters on any comma-separated status list, so each chip matches
// exactly what its label promises: a closed case is not "resolved", and every
// status still awaiting staff work counts as active.
const FILTERS = [
  { key: 'all', label: 'All', statuses: '' },
  {
    key: 'active',
    label: 'Active',
    statuses: 'submitted,under_review,in_progress,awaiting_info',
  },
  { key: 'resolved', label: 'Resolved', statuses: 'resolved' },
  { key: 'closed', label: 'Closed', statuses: 'closed' },
];

const EMPTY_COPY = {
  all: 'Reports you submit will appear here with their status.',
  active: 'No report is still being worked on.',
  resolved: 'No report has been resolved yet.',
  closed: 'No report has been closed yet.',
};

export default function MyReportsScreen() {
  const router = useRouter();
  const [filter, setFilter] = useState('all');
  const [reports, setReports] = useState([]);
  // The API sends 20 per page; without this the list quietly stopped at 20.
  const [nextPage, setNextPage] = useState(null);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState('');

  const fetchPage = useCallback(async (activeFilter, page) => {
    const statuses =
      FILTERS.find((entry) => entry.key === activeFilter)?.statuses || '';
    const query = [`page=${page}`];
    if (statuses) query.push(`status=${statuses}`);
    return api(`/api/reports/?${query.join('&')}`);
  }, []);

  const load = useCallback(
    async (activeFilter) => {
      setLoading(true);
      const result = await fetchPage(activeFilter, 1);
      if (result.ok) {
        setReports(result.data.results);
        setNextPage(result.data.next ? 2 : null);
        setError('');
      } else {
        setReports([]);
        setNextPage(null);
        setError(errorMessage(result.data, 'Could not load your reports.'));
      }
      setLoading(false);
    },
    [fetchPage],
  );

  useFocusEffect(
    useCallback(() => {
      load(filter);
    }, [filter, load]),
  );

  const loadMore = async () => {
    if (!nextPage || loadingMore) return;
    setLoadingMore(true);
    const result = await fetchPage(filter, nextPage);
    if (result.ok) {
      setReports((current) => [...current, ...result.data.results]);
      setNextPage(result.data.next ? nextPage + 1 : null);
      setError('');
    } else {
      setError(errorMessage(result.data, 'Could not load the next page.'));
    }
    setLoadingMore(false);
  };

  return (
    <ScreenBackground variant="compact">
      <View style={styles.header}>
        <Text style={styles.title}>My Reports</Text>
      </View>

      <View style={styles.chips}>
        {FILTERS.map((item) => {
          const active = filter === item.key;
          return (
            <Pressable
              key={item.key}
              onPress={() => setFilter(item.key)}
              style={[styles.chip, active && styles.chipActive]}
            >
              <Text style={[styles.chipText, active && styles.chipTextActive]}>
                {item.label}
              </Text>
            </Pressable>
          );
        })}
      </View>

      <ScrollView contentContainerStyle={styles.list} showsVerticalScrollIndicator={false}>
        {loading ? (
          <ActivityIndicator color={colors.brand700} style={{ marginTop: spacing.xxl }} />
        ) : (
          <>
            {error ? <ErrorBanner message={error} /> : null}
            {reports.length === 0
              ? !error && <EmptyState title="Nothing here yet" message={EMPTY_COPY[filter]} />
              : reports.map((report) => (
                  <ReportCard
                    key={report.id}
                    report={report}
                    onPress={() => router.push(`/reports/${report.id}`)}
                  />
                ))}
          </>
        )}

        {nextPage ? (
          <Pressable
            onPress={loadMore}
            disabled={loadingMore}
            style={({ pressed }) => [styles.more, pressed && { opacity: 0.85 }]}
            accessibilityRole="button"
          >
            <Text style={styles.moreLabel}>{loadingMore ? 'Loading…' : 'Load more'}</Text>
          </Pressable>
        ) : null}
      </ScrollView>
    </ScreenBackground>
  );
}

const styles = StyleSheet.create({
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: spacing.xl,
    // The shallow top band ends just above this, so the title stays on light art.
    paddingTop: spacing.xxxl,
  },
  title: { fontSize: 26, fontFamily: fonts.bold, color: colors.textPrimary },
  chips: {
    flexDirection: 'row',
    gap: spacing.sm,
    paddingHorizontal: spacing.xl,
    paddingVertical: spacing.lg,
  },
  chip: {
    paddingHorizontal: spacing.lg,
    paddingVertical: 10,
    borderRadius: radii.pill,
    backgroundColor: 'rgba(255,255,255,0.6)',
  },
  chipActive: { backgroundColor: colors.brand600 },
  chipText: { fontSize: 13, fontFamily: fonts.medium, color: colors.textPrimary },
  chipTextActive: { color: colors.white },
  list: {
    paddingHorizontal: spacing.xl,
    paddingBottom: layout.tabBarHeight + spacing.lg,
  },
  more: {
    height: 50,
    borderRadius: radii.button,
    borderWidth: 1.5,
    borderColor: colors.brand700,
    alignItems: 'center',
    justifyContent: 'center',
    marginTop: spacing.sm,
  },
  moreLabel: { fontSize: 14, fontFamily: fonts.semi, color: colors.brand700 },
});
