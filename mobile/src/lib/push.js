import Constants from 'expo-constants';
import { Platform } from 'react-native';

import { api } from './api';

/**
 * Phone alerts.
 *
 * The server sends one general sentence — "You have a new update in iCare" —
 * and never the message itself, because a lock screen can be read by anyone who
 * picks up the phone (see backend/accounts/push.py). The real text waits inside
 * the app, behind the password.
 *
 * Nothing here is required for the app to work. A phone without permission, a
 * browser, or a build with no Expo project ID simply gets no alerts; the in-app
 * Updates screen still lists everything.
 *
 * `expo-notifications` is loaded on demand, never at the top of the file. In
 * Expo Go that package can fail while it loads (its native module is missing or
 * not registered), and a top-level import turned that into a red screen before
 * the app could draw anything: "Cannot read property 'EventEmitter' of
 * undefined". Loaded here, the failure stays inside this file.
 */

// The Expo project that owns the token. It comes from the app config, or from
// EXPO_PUBLIC_EAS_PROJECT_ID for a build that is not linked yet.
function projectId() {
  return (
    Constants?.expoConfig?.extra?.eas?.projectId ||
    Constants?.easConfig?.projectId ||
    process.env.EXPO_PUBLIC_EAS_PROJECT_ID ||
    null
  );
}

// The package exports these as TypeScript-only enums, so their values are used
// directly: AndroidImportance.DEFAULT and AndroidNotificationVisibility.PRIVATE.
const ANDROID_IMPORTANCE_DEFAULT = 5;
const ANDROID_LOCKSCREEN_PRIVATE = 2;

let registeredToken = null;
let notificationsPromise = null;

/** The notifications module, or null when this phone cannot load it. */
async function notificationsModule() {
  if (Platform.OS === 'web') return null;
  if (!notificationsPromise) {
    notificationsPromise = import('expo-notifications')
      .then((module) => {
        // Shown when an alert arrives while the app is open.
        module.setNotificationHandler({
          handleNotification: async () => ({
            shouldShowBanner: true,
            shouldShowList: true,
            shouldPlaySound: false,
            shouldSetBadge: false,
          }),
        });
        return module;
      })
      .catch(() => null);
  }
  return notificationsPromise;
}

/** Ask for permission and bind this phone to the signed-in account. */
export async function registerPush() {
  if (Platform.OS === 'web') return null;
  const id = projectId();
  if (!id) {
    // Without a project ID the phone cannot be issued a token, so the app
    // stays quiet instead of asking for a permission it cannot use.
    return null;
  }
  const Notifications = await notificationsModule();
  if (!Notifications) return null;
  try {
    let permission = await Notifications.getPermissionsAsync();
    if (!permission.granted) {
      permission = await Notifications.requestPermissionsAsync();
    }
    if (!permission.granted) return null;

    if (Platform.OS === 'android') {
      await Notifications.setNotificationChannelAsync('default', {
        name: 'iCare updates',
        importance: ANDROID_IMPORTANCE_DEFAULT,
        // No hidden detail on the lock screen: the channel is deliberately
        // private, and the message text is general anyway.
        lockscreenVisibility: ANDROID_LOCKSCREEN_PRIVATE,
      });
    }

    const token = (await Notifications.getExpoPushTokenAsync({ projectId: id })).data;
    if (!token) return null;
    registeredToken = token;
    await api('/api/notifications/device/', {
      method: 'POST',
      body: { token, platform: Platform.OS },
    });
    return token;
  } catch {
    // A refused permission or an offline server is not an error the student
    // needs to see: the in-app list keeps working.
    return null;
  }
}

/**
 * Release this phone. Called when the person signs out or leaves the app, so a
 * shared phone does not keep receiving the last student's alerts.
 */
export async function releasePush() {
  if (!registeredToken) return;
  try {
    await api('/api/notifications/device/', {
      method: 'DELETE',
      body: { token: registeredToken },
    });
  } catch {
    // Best effort. The next account to sign in takes the token over anyway.
  }
  registeredToken = null;
}
