import { useEffect, useState } from 'react';
import { Keyboard, Platform } from 'react-native';

/**
 * Height of the on-screen keyboard, or 0 when it is hidden.
 *
 * ScreenBackground reserves this much space at the bottom of the screen instead
 * of resizing the whole view, so the absolutely positioned background artwork
 * keeps its full size while a scroll view above the keyboard gets shorter. The
 * focused input then stays visible and the page does not jump.
 *
 * Android already shrinks the window when the keyboard opens
 * (`softwareKeyboardLayoutMode: "resize"` in app.json), so reserving space
 * there as well would push content up twice. Only iOS needs it.
 */
export function useKeyboardShift() {
  const [height, setHeight] = useState(0);

  useEffect(() => {
    if (Platform.OS !== 'ios') return undefined;
    const show = Keyboard.addListener('keyboardWillShow', (event) => {
      const next = event.endCoordinates?.height || 0;
      setHeight(Number.isFinite(next) ? next : 0);
    });
    const hide = Keyboard.addListener('keyboardWillHide', () => {
      setHeight(0);
    });
    return () => {
      show.remove();
      hide.remove();
    };
  }, []);

  return height;
}
