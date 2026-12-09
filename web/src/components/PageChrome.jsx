import { createContext, useContext } from 'react';

/**
 * Lets a detail page name itself in the topbar.
 *
 * The breadcrumb and heading live in Layout, above the routed page, so the page
 * cannot render them directly. It reports the label once its record loads and
 * Layout shows the real report number or announcement title instead of a
 * generic "Detail".
 */
export const PageChromeContext = createContext({
  setPageLabel: () => {},
});

export function usePageChrome() {
  return useContext(PageChromeContext);
}
