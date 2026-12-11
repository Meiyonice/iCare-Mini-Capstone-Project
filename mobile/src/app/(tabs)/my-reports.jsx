import { Ionicons } from '@expo/vector-icons';
import { useFocusEffect, useRouter } from 'expo-router';
import { useCallback, useRef, useState } from 'react';
import {
  ActivityIndicator,
  Pressable,
  RefreshControl,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';

import FilterBar from '../../components/FilterBar';
import ReportCard from '../../components/ReportCard';
import { EmptyState, ErrorBanner, ScreenBackground } from '../../components/ui';
import { api, errorMessage } from '../../lib/api';
import { useLiveRefresh } from '../../lib/poll';
import { clearReportsDirty, reportsNeedRefresh } from '../../lib/refresh';
import { colors, fonts, layout, radii, spacing } from '../../theme/tokens';

// One chip per status the Help page explains, so every status a report can
// carry can also be found here. The API filters on a comma-separated status
// list, so each chip asks for exactly one status; a closed case is not shown
// as resolved.
const FILTERS = [
  { key: 'all', label: 'All', statuses: '' },
  { key: 'submitted', label: 'Submitted', statuses: 'submitted' },
  { key: 'under_review', label: 'In Review', statuses: 'under_review' },
  { key: 'in_progress', label: 'In Progress', statuses: 'in_progress' },
  { key: 'awaiting_info', label: 'Awaiting Info', statuses: 'awaiting_info' },
  { key: 'resolved', label: 'Resolved', statuses: 'resolved' },
  { key: 'closed', label: 'Closed', statuses: 'closed' },
];

const EMPTY_COPY = {
  all: 'Reports you submit will appear here with their status.',
  submitted: 'No report is waiting to be opened.',
  under_review: 'No report is under review right now.',
  in_progress: 'No report is being worked on right now.',
  awaiting_info: 'No report is waiting for more detail from you.',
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
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState('');

  const fetchPage = useCallback(async (activeFilter, page) => {
    const statuses =
      FILTERS.find((entry) => entry.key === activeFilter)?.statuses || '';
    const query = [`page=${page}`];
    if (statuses) query.push(`status=${statuses}`);
    return api(`/api/reports/?${query.join('&')}`);
  }, []);

  const load = useCallback(
    async (activeFilter, { quiet = false } = {}) => {
      if (!quiet) setLoading(true);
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
      setRefreshing(false);
    },
    [fetchPage],
  );

  // Load on arrival and when the chip changes. Switching tabs no longer throws
  // the list away and fetches it again; it keeps the scroll position and the
  // already-loaded reports.
  const loadedFilter = useRef(null);
  useFocusEffect(
    useCallback(() => {
      if (reportsNeedRefresh() || loadedFilter.current !== filter) {
        clearReportsDirty();
        loadedFilter.current = filter;
        load(filter);
      }
    }, [filter, load]),
  );

  // New replies and status changes reach this list without a pull-to-refresh.
  useLiveRefresh(
    useCallback(() => {
      clearReportsDirty();
      load(filter, { quiet: true });
    }, [filter, load]),
  );

  const refresh = () => {
    setRefreshing(true);
    clearReportsDirty();
    load(filter, { quiet: true });
  };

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
    <ScreenBackground>
      <View style={styles.header}>
        <Text style={styles.title}>My Reports</Text>
        {/* The page's own icon from the tab bar, in the same top-right slot as
            Updates. Tap it to reload the list; the spinner shows that the tap
            was taken, so a refresh with no new report does not look broken. */}
        <Pressable
          onPress={refresh}
          hitSlop={8}
          accessibilityRole="button"
          accessibilityLabel="Refresh your reports"
          style={styles.refresh}
        >
          {refreshing ? (
            <ActivityIndicator size="small" color={colors.white} />
          ) : (
            <Ionicons name="document-text-outline" size={22} color={colors.white} />
          )}
        </Pressable>
      </View>

      <FilterBar items={FILTERS} value={filter} onChange={setFilter} />

      <ScrollView
        contentContainerStyle={styles.list}
        showsVerticalScrollIndicator={false}
        refreshControl={
          <RefreshControl
            refreshing={refreshing}
            onRefresh={refresh}
            tintColor={colors.brand700}
            colors={[colors.brand700]}
          />
        }
      >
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
    // On the artwork's purple band, like Home, Updates and Profile.
    paddingTop: spacing.lg,
  },
  title: { fontSize: 26, fontFamily: fonts.bold, color: colors.white },
  refresh: { width: 32, height: 32, alignItems: 'center', justifyContent: 'center' },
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
