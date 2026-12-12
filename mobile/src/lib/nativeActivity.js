/**
 * Native activities (image/document pickers, media permission dialogs) make
 * Android report AppState "background" while they cover the app. The sign-out
 * policy must wait for those activities to close, otherwise the student is
 * signed out in the middle of picking evidence.
 *
 * The app deliberately keeps tokens in memory only, so once the picker
 * activity is gone the session is released as before.
 */
let count = 0;

export function beginNativeActivity() {
  count += 1;
}

export function endNativeActivity() {
  if (count > 0) count -= 1;
}

export function isNativeActivityActive() {
  return count > 0;
}
