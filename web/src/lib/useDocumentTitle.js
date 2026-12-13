import { useEffect } from 'react';

const SUFFIX = ' · iCare';

/**
 * Name the page in the browser tab.
 *
 * The shell's `<title>` used to be set only by the signed-in Layout effect, so
 * signing out left the last dashboard title behind and the auth pages had no
 * title of their own. Every screen now asks for its title, and unmounting
 * restores whatever was there before.
 */
export function useDocumentTitle(title) {
  useEffect(() => {
    const previous = document.title;
    document.title = title ? `${title}${SUFFIX}` : 'iCare';
    return () => {
      document.title = previous;
    };
  }, [title]);
}
