import { Stack } from 'expo-router';

import { colors } from '../../theme/tokens';

export default function AuthLayout() {
  return (
    <Stack
      screenOptions={{
        headerShown: false,
        contentStyle: { backgroundColor: colors.lav200 },
        animation: 'slide_from_right',
      }}
    />
  );
}
