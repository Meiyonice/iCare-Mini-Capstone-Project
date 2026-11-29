/**
 * iCare design tokens for React Native.
 * Mirrors web/src/styles/tokens.css — values sampled from the supplied
 * backgrounds and the eight Figma screens. Keep both files in step.
 */

export const colors = {
  brand900: '#512D8B',
  brand800: '#53318D',
  brand700: '#5C3598',
  brand600: '#5F389C',
  brand500: '#7C58B8',

  lav400: '#D5B8F1',
  lav300: '#DEC0F6',
  lav200: '#E2C8F9',
  lav100: '#EDDEFB',

  surface: '#EFE2FD',
  surfaceRaised: '#F2E2FC',
  surfaceInput: '#EDDFFD',
  surfaceLight: '#F1E6FF', // unselected option card on Submit a Concern

  waveLight: '#CFB0EE',
  waveMid: '#CCA7EA',
  waveDeep: '#A177CF',

  textPrimary: '#160033',
  textSecondary: '#4C2D77',
  textMuted: '#7B62A3',
  textOnBrand: '#FFFFFF',

  white: '#FFFFFF',
  danger: '#B3261E',
};

export const status = {
  submitted: { bg: '#E6D9FB', fg: '#5C3598', label: 'Submitted' },
  under_review: { bg: '#FBE0C0', fg: '#A9691F', label: 'In Review' },
  in_progress: { bg: '#FBE0C0', fg: '#A9691F', label: 'In Progress' },
  awaiting_info: { bg: '#D8E6FB', fg: '#2D5590', label: 'Awaiting Info' },
  resolved: { bg: '#BEE4DB', fg: '#2F6F5A', label: 'Resolved' },
  closed: { bg: '#DED7E6', fg: '#4A4354', label: 'Closed' },
};

export const radii = {
  card: 22,
  input: 20,
  button: 22,
  pill: 999,
  sm: 12,
};

// The tab bar floats over the screen artwork. Tab screens add its height to
// their scroll padding so the last card clears the bar.
export const layout = { tabBarHeight: 66 };

export const spacing = {
  xs: 4,
  sm: 8,
  md: 12,
  lg: 16,
  xl: 20,
  xxl: 24,
  xxxl: 32,
};

// Poppins, matching the Figma type. Registered in src/app/_layout.jsx.
export const fonts = {
  regular: 'Poppins_400Regular',
  medium: 'Poppins_500Medium',
  semi: 'Poppins_600SemiBold',
  bold: 'Poppins_700Bold',
};

export const shadow = {
  card: {
    shadowColor: '#512D8B',
    shadowOpacity: 0.08,
    shadowRadius: 18,
    shadowOffset: { width: 0, height: 6 },
    elevation: 3,
  },
};
