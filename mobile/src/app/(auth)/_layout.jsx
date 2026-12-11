import { Stack } from 'expo-router';

import { colors } from '../../theme/tokens';

export default function AuthLayout() {
  return (
    <Stack
      screenOptions={{
        headerShown: false,
        // Where the artwork does not reach, the screen ends in the same colour
        // as the foot of the waves instead of a separate lavender block.
        contentStyle: { backgroundColor: colors.waveDeep },
        // Login, Register and Create Account are a forward flow, so they slide
        // in from the right over a slightly shorter duration than the default
        // (Android's default 350ms felt sluggish next to the entry animations).
        animation: 'slide_from_right',
        animationDuration: 240,
      }}
    />
  );
}
