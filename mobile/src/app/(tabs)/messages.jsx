import { Ionicons } from '@expo/vector-icons';
import { useFocusEffect, useRouter } from 'expo-router';
import { useCallback, useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';

import { EmptyState, ScreenBackground } from '../../components/ui';
import { api } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { formatDateTime } from '../../lib/format';
import { colors, fonts, layout, radii, shadow, spacing } from '../../theme/tokens';

// Staff replies and report updates arrive here as notifications; the
// conversation itself lives in the report.
const ICON_BY_KIND = {
  access_expiring: 'time-outline',
  access_expired: 'lock-closed-outline',
  report_update: 'document-text-outline',
  new_message: 'chatbubble-outline',
  security_alert: 'shield-checkmark-outline',
  announcement: 'megaphone-outline',
  maintenance: 'construct-outline',
  system: 'information-circle-outline',
};

export default function NotificationsScreen() {
  const router = useRouter();
  const { refreshUser } = useAuth();
  const [items, setItems] = useState([]);
  const [nextPage, setNextPage] = useState(null);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);

  const load = useCallback(async () => {
    const result = await api('/api/notifications/?page=1');
    if (result.ok) {
      setItems(result.data.results);
      // The API sends 20 per page; older notices stay reachable.
      setNextPage(result.data.next ? 2 : null);
    } else {
      setItems([]);
      setNextPage(null);
    }
    setLoading(false);
    refreshUser();
  }, [refreshUser]);

  useFocusEffect(
    useCallback(() => {
      load();
    }, [load]),
  );

  const loadMore = async () => {
    if (!nextPage || loadingMore) return;
    setLoadingMore(true);
    const result = await api(`/api/notifications/?page=${nextPage}`);
    if (result.ok) {
      setItems((current) => [...current, ...result.data.results]);
      setNextPage(result.data.next ? nextPage + 1 : null);
    }
    setLoadingMore(false);
  };

  const open = async (item) => {
    if (!item.is_read) {
      await api(`/api/notifications/${item.id}/read/`, { method: 'POST' });
      setItems((current) =>
        current.map((entry) =>
          entry.id === item.id ? { ...entry, is_read: true } : entry,
        ),
      );
      refreshUser();
    }
    if (item.announcement_id) router.push(`/announcements/${item.announcement_id}`);
    else if (item.report) router.push(`/reports/${item.report}`);
  };

  // Opening every notice one by one was the only way to clear the badge.
  const markAll = async () => {
    const result = await api('/api/notifications/read-all/', { method: 'POST' });
    if (result.ok) {
      setItems((current) =>
        current.map((entry) => ({ ...entry, is_read: true, read_at: entry.read_at || new Date().toISOString() })),
      );
      refreshUser();
    }
  };

  const unreadCount = items.filter((entry) => !entry.is_read).length;

  return (
    <ScreenBackground>
      <View style={styles.header}>
        <Text style={styles.title}>Notifications</Text>
        {unreadCount > 0 ? (
          <Pressable
            onPress={markAll}
            hitSlop={8}
            accessibilityRole="button"
            accessibilityLabel={`Mark all ${unreadCount} notifications as read`}
          >
            <Text style={styles.markAll}>Mark all read</Text>
          </Pressable>
        ) : (
          <Ionicons name="notifications-outline" size={22} color={colors.white} />
        )}
      </View>

      <ScrollView contentContainerStyle={styles.list} showsVerticalScrollIndicator={false}>
        {loading ? (
          <ActivityIndicator color={colors.brand700} style={{ marginTop: spacing.xxl }} />
        ) : items.length === 0 ? (
          <EmptyState
            icon="notifications-outline"
            title="No notifications yet"
            message="Replies from school staff, updates about your reports and school notices appear here."
          />
        ) : (
          items.map((item) => (
            <Pressable
              key={item.id}
              onPress={() => open(item)}
              style={[styles.card, !item.is_read && styles.cardUnread]}
            >
              <View style={styles.iconWrap}>
                <Ionicons
                  name={ICON_BY_KIND[item.kind] || 'information-circle-outline'}
                  size={20}
                  color={colors.brand700}
                />
              </View>
              <View style={styles.body}>
                <Text style={styles.itemTitle}>{item.title}</Text>
                {item.body ? (
                  <Text style={styles.itemBody} numberOfLines={2}>
                    {item.body}
                  </Text>
                ) : null}
                <Text style={styles.itemDate}>{formatDateTime(item.created_at)}</Text>
              </View>
              {!item.is_read ? <View style={styles.unreadDot} /> : null}
            </Pressable>
          ))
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
    // On the artwork's purple band, like the greeting on Home.
    paddingTop: spacing.lg,
    paddingBottom: spacing.md,
  },
  title: { fontSize: 26, fontFamily: fonts.bold, color: colors.white },
  markAll: { fontSize: 13, fontFamily: fonts.semi, color: colors.white },
  list: {
    paddingHorizontal: spacing.xl,
    paddingBottom: layout.tabBarHeight + spacing.lg,
  },
  card: {
    flexDirection: 'row',
    gap: spacing.md,
    backgroundColor: colors.surface,
    borderRadius: radii.card,
    padding: spacing.lg,
    marginBottom: spacing.md,
    ...shadow.card,
  },
  cardUnread: { borderWidth: 1, borderColor: colors.brand600 },
  iconWrap: {
    width: 40,
    height: 40,
    borderRadius: 20,
    backgroundColor: colors.lav100,
    alignItems: 'center',
    justifyContent: 'center',
  },
  body: { flex: 1 },
  itemTitle: { fontSize: 14, fontFamily: fonts.semi, color: colors.textPrimary },
  itemBody: {
    marginTop: 2,
    fontSize: 13,
    fontFamily: fonts.regular,
    color: colors.textSecondary,
    lineHeight: 18,
  },
  itemDate: {
    marginTop: 4,
    fontSize: 11,
    fontFamily: fonts.regular,
    color: colors.textMuted,
  },
  unreadDot: {
    width: 9,
    height: 9,
    borderRadius: 5,
    backgroundColor: colors.brand700,
    marginTop: 4,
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
