import { Ionicons } from '@expo/vector-icons';
import { Redirect, Tabs, useRouter } from 'expo-router';
import { Fragment } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { useAuth } from '../../lib/auth';
import { colors, fonts, radii } from '../../theme/tokens';

const ICONS = {
  home: 'home',
  'my-reports': 'document-text',
  messages: 'notifications',
  profile: 'person',
};

/**
 * The raised submit action in the middle of the bar.
 *
 * It is not a tab — it opens the report form, which lives outside the tab
 * navigator — but it sits between the tabs so a concern can be started from any
 * screen with one tap. Its centre falls on the same line as the tab icons.
 */
function SubmitTab() {
  const router = useRouter();

  return (
    <Pressable
      onPress={() => router.push('/submit')}
      style={styles.tab}
      accessibilityRole="button"
      accessibilityLabel="Submit a concern"
    >
      <View style={styles.submitButton}>
        <Ionicons name="add" size={26} color={colors.white} />
      </View>
    </Pressable>
  );
}

function TabBar({ state, descriptors, navigation }) {
  const insets = useSafeAreaInsets();
  const router = useRouter();
  const { user } = useAuth();
  const unread = user?.unread_notifications || 0;

  // The `navigation` prop is not guaranteed by every tab-bar signature, so fall
  // back to the router. Without this a tab press threw
  // "Cannot read properties of undefined (reading 'navigate')".
  const goTo = (route) => {
    if (navigation?.navigate) navigation.navigate(route.name);
    else router.navigate(`/${route.name}`);
  };

  return (
    // The bar floats on top of the screen artwork, so the artwork itself fills
    // its rounded top notches — the same as the Figma frames.
    <View style={styles.barShell} pointerEvents="box-none">
      {/* Clamped for the same reason as elsewhere: a bogus native inset would
          otherwise make the floating bar cover half the screen. */}
      <View
        style={[
          styles.bar,
          {
            paddingBottom: Math.min(
              Math.max(Number.isFinite(insets.bottom) ? insets.bottom : 0, 10),
              48,
            ),
          },
        ]}
      >
        {state.routes.map((route, index) => {
          const focused = state.index === index;
          const label = descriptors[route.key]?.options?.title ?? route.name;
          const icon = ICONS[route.name] || 'ellipse';

          return (
            // The submit action is placed in the middle slot of the bar.
            <Fragment key={route.key}>
              {index === 2 ? <SubmitTab /> : null}
              <Pressable
                onPress={() => goTo(route)}
                style={styles.tab}
                accessibilityRole="button"
                accessibilityState={{ selected: focused }}
                accessibilityLabel={label}
              >
                <View style={[styles.iconWrap, focused && styles.iconWrapActive]}>
                  <Ionicons
                    name={focused ? icon : `${icon}-outline`}
                    size={21}
                    color={focused ? colors.brand700 : colors.textMuted}
                  />
                  {route.name === 'messages' && unread > 0 ? (
                    <View style={styles.badge}>
                      <Text style={styles.badgeText}>{unread > 9 ? '9+' : unread}</Text>
                    </View>
                  ) : null}
                </View>
              </Pressable>
            </Fragment>
          );
        })}
      </View>
    </View>
  );
}

export default function TabsLayout() {
  const { user, loading } = useAuth();

  if (loading) return null;
  if (!user) return <Redirect href="/(auth)/login" />;

  return (
    <Tabs
      tabBar={(props) => <TabBar {...props} />}
      screenOptions={{
        headerShown: false,
        sceneStyle: { backgroundColor: colors.lav200 },
        // Tab screens cross-fade instead of cutting; the tab bar itself stays
        // put, so only the content changes.
        animation: 'fade',
      }}
    >
      <Tabs.Screen name="home" options={{ title: 'Home' }} />
      <Tabs.Screen name="my-reports" options={{ title: 'My Reports' }} />
      <Tabs.Screen name="messages" options={{ title: 'Notifications' }} />
      <Tabs.Screen name="profile" options={{ title: 'Profile' }} />
    </Tabs>
  );
}

const styles = StyleSheet.create({
  barShell: { position: 'absolute', left: 0, right: 0, bottom: 0 },
  bar: {
    flexDirection: 'row',
    backgroundColor: colors.surfaceRaised,
    borderTopLeftRadius: radii.card,
    borderTopRightRadius: radii.card,
    paddingTop: 10,
    paddingHorizontal: 8,
  },
  // Icons only: the label row is gone, so every slot is one icon tall and the
  // raised submit circle can share that line.
  tab: { flex: 1, alignItems: 'center', justifyContent: 'center' },
  iconWrap: {
    width: 44,
    height: 28,
    borderRadius: 14,
    alignItems: 'center',
    justifyContent: 'center',
  },
  iconWrapActive: { backgroundColor: colors.lav300 },
  // A little taller than the icon slot and pulled level with it, so the circle
  // breaks the bar edge above and below by the same amount.
  submitButton: {
    width: 46,
    height: 46,
    borderRadius: 23,
    marginVertical: -9,
    backgroundColor: colors.brand700,
    alignItems: 'center',
    justifyContent: 'center',
    shadowColor: colors.brand900,
    shadowOpacity: 0.3,
    shadowRadius: 10,
    shadowOffset: { width: 0, height: 4 },
    elevation: 6,
  },
  badge: {
    position: 'absolute',
    top: -2,
    right: 2,
    minWidth: 16,
    height: 16,
    borderRadius: 8,
    backgroundColor: '#E0403F',
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: 3,
  },
  badgeText: { color: colors.white, fontSize: 9, fontFamily: fonts.bold },
});
