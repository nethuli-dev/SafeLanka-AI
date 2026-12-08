import { useLayoutEffect, useRef, type RefObject } from 'react'
import { useLocation } from 'react-router'

/**
 * After moving to another page (a link, or the browser's Back and Forward),
 * start at the top of the new page and put keyboard focus on its main heading.
 *
 * Focusing the heading is what tells screen-reader users that the page
 * changed: it is read once, so no separate live announcement is added. Only a
 * change of path counts: the first load, re-selecting the current page and
 * in-page jumps (such as a citation moving focus to its source card) are left
 * alone, so focus never moves while someone is working within a page.
 *
 * Back and Forward also start at the top: pages do not keep their content when
 * left (see the frontend README), so an old scroll position would not match
 * what is on screen. The browser's own scroll restoration is turned off so it
 * cannot override this.
 *
 * Page headings have tabIndex -1 so they can take focus without becoming tab stops.
 */
export function usePageChangeFocus(mainRef: RefObject<HTMLElement | null>) {
  const { pathname } = useLocation()
  const previousPathname = useRef(pathname)

  useLayoutEffect(() => {
    if ('scrollRestoration' in window.history) window.history.scrollRestoration = 'manual'
  }, [])

  // Layout effect: runs after the new page is in the DOM but before it is painted.
  useLayoutEffect(() => {
    if (previousPathname.current === pathname) return
    previousPathname.current = pathname

    window.scrollTo(0, 0)
    const main = mainRef.current
    const target = main?.querySelector<HTMLElement>('h1[tabindex="-1"]') ?? main
    target?.focus({ preventScroll: true })
  }, [pathname, mainRef])
}
