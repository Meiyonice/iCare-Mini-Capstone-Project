import { Ionicons } from '@expo/vector-icons';
import { useFocusEffect, useRouter } from 'expo-router';
import { useCallback, useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';

import { EmptyState, ScreenBackground } from '../../components/ui';
import { api } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { formatDateTime } from '../../lib/format';
import { colors, fonts, layout, radii, shadow, spacing } from '../../theme/tokens';

const ICON_BY_KIND = {
  access_expiring: 'time-outline',
  access_expired: 'lock-closed-outline',
  report_update: 'document-text-outline',
  new_message: 'chatbubble-outline',
  announcement: 'megaphone-outline',
  maintenance: 'construct-outline',
  system: 'information-circle-outline',
};

export default function MessagesScreen() {
  const router = useRouter();
  const { refreshUser } = useAuth();
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    const result = await api('/api/notifications/');
    setItems(result.ok ? result.data.results : []);
    setLoading(false);
    refreshUser();
  }, [refreshUser]);

  useFocusEffect(
    useCallback(() => {
      load();
    }, [load]),
  );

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
        <Text style={styles.title}>Messages</Text>
        {unreadCount > 0 ? (
          <Pressable
            onPress={markAll}
            hitSlop={8}
            accessibilityRole="button"
            accessibilityLabel={`Mark all ${unreadCount} messages as read`}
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
            icon="chatbubble-ellipses-outline"
            title="No messages yet"
            message="Replies from school staff and updates about your reports appear here."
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
});
