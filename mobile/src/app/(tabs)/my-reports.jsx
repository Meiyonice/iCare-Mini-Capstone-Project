import { Ionicons } from '@expo/vector-icons';
import { useFocusEffect, useRouter } from 'expo-router';
import { useCallback, useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';

import ReportCard from '../../components/ReportCard';
import { EmptyState, ScreenBackground } from '../../components/ui';
import { api } from '../../lib/api';
import { colors, fonts, layout, radii, spacing } from '../../theme/tokens';

const FILTERS = [
  { key: 'all', label: 'All' },
  { key: 'in_progress', label: 'In Progress' },
  { key: 'resolved', label: 'Resolved' },
];

export default function MyReportsScreen() {
  const router = useRouter();
  const [filter, setFilter] = useState('all');
  const [reports, setReports] = useState([]);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async (activeFilter) => {
    setLoading(true);
    const query = activeFilter === 'all' ? '' : `?status=${activeFilter}`;
    const result = await api(`/api/reports/${query}`);
    if (result.ok) setReports(result.data.results);
    else setReports([]);
    setLoading(false);
  }, []);

  useFocusEffect(
    useCallback(() => {
      load(filter);
    }, [filter, load]),
  );

  return (
    <ScreenBackground variant="app2">
      <View style={styles.header}>
        <Text style={styles.title}>My Reports</Text>
        <Ionicons name="options-outline" size={22} color={colors.brand700} />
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
        ) : reports.length === 0 ? (
          <EmptyState
            title="Nothing here yet"
            message="Reports you submit will appear here with their status."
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
    gap: spacing.md,
    paddingHorizontal: spacing.xl,
    paddingVertical: spacing.lg,
  },
  chip: {
    paddingHorizontal: spacing.xl,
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
});
