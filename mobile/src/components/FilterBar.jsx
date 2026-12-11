import { useCallback, useRef, useState } from 'react';
import { Ionicons } from '@expo/vector-icons';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';

import { colors, fonts, radii, spacing } from '../theme/tokens';

/**
 * The pill filter row shared by My Reports and Updates.
 *
 * The row can hold more chips than the screen is wide (seven report statuses),
 * so it scrolls sideways. Two rules keep it usable:
 *
 * 1. A chip is never faded. Chips used to fade to invisible at the edge, so
 *    "Announcements" looked missing until the row was dragged. Now a chip that
 *    is only half on screen still reads in full, which is the hint that more
 *    chips follow.
 * 2. A small arrow sits at the right when more chips are off screen. It jumps
 *    the row forward, so nobody has to guess that the row scrolls.
 */
export default function FilterBar({ items, value, onChange }) {
  const scroller = useRef(null);
  const [scrollX, setScrollX] = useState(0);
  const [viewport, setViewport] = useState(0);
  const [contentWidth, setContentWidth] = useState(0);

  // A few points of tolerance so the arrow disappears only when the end is
  // really reached, not one frame early.
  const moreToRight = contentWidth > 0 && scrollX + viewport < contentWidth - 12;

  const scrollForward = useCallback(() => {
    const step = Math.max(viewport * 0.72, 140);
    scroller.current?.scrollTo({
      x: Math.min(scrollX + step, contentWidth),
      animated: true,
    });
  }, [contentWidth, scrollX, viewport]);

  return (
    <View style={styles.shell}>
      <ScrollView
        ref={scroller}
        horizontal
        showsHorizontalScrollIndicator={false}
        onScroll={(event) => setScrollX(event.nativeEvent.contentOffset.x)}
        onLayout={(event) => setViewport(event.nativeEvent.layout.width)}
        onContentSizeChange={(width) => setContentWidth(width)}
        scrollEventThrottle={16}
        contentContainerStyle={styles.content}
      >
        {items.map((item) => {
          const active = value === item.key;
          return (
            <Pressable
              key={item.key}
              onPress={() => onChange(item.key)}
              style={[styles.chip, active && styles.chipActive]}
              accessibilityRole="tab"
              accessibilityState={{ selected: active }}
            >
              <Text style={[styles.chipText, active && styles.chipTextActive]}>
                {item.label}
              </Text>
            </Pressable>
          );
        })}
      </ScrollView>

      {moreToRight ? (
        <Pressable
          onPress={scrollForward}
          style={styles.nudge}
          hitSlop={10}
          accessibilityRole="button"
          accessibilityLabel="Show more filters"
        >
          <Ionicons name="chevron-forward" size={16} color={colors.brand700} />
        </Pressable>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  shell: { flexGrow: 0, position: 'relative' },
  content: {
    gap: spacing.sm,
    paddingHorizontal: spacing.xl,
    // Room at the end, so the last chip is not left under the arrow.
    paddingRight: spacing.xl + 20,
    paddingVertical: spacing.lg,
  },
  chip: {
    paddingHorizontal: 14,
    paddingVertical: 10,
    borderRadius: radii.pill,
    backgroundColor: 'rgba(255,255,255,0.6)',
  },
  chipActive: { backgroundColor: colors.brand600 },
  chipText: { fontSize: 13, fontFamily: fonts.medium, color: colors.textPrimary },
  chipTextActive: { color: colors.white },
  nudge: {
    position: 'absolute',
    right: 8,
    top: spacing.lg + 6,
    width: 28,
    height: 28,
    borderRadius: 14,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: 'rgba(255,255,255,0.92)',
  },
});
