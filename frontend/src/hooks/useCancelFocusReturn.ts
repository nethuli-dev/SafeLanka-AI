import { useLayoutEffect, useRef, type FocusEvent } from 'react'

/**
 * Keep keyboard focus when a Cancel button disappears.
 *
 * Cancel is shown only while a request runs. When the request ends (result,
 * error or cancel) and Cancel had focus, focus would fall back to the page;
 * this puts it on the submit button instead. Focus is never taken from
 * anywhere else, so typing is not interrupted. Same behaviour as the Ask page.
 */
export function useCancelFocusReturn(busy: boolean) {
  const submitRef = useRef<HTMLButtonElement>(null)
  const cancelHasFocusRef = useRef(false)

  useLayoutEffect(() => {
    if (busy || !cancelHasFocusRef.current) return
    cancelHasFocusRef.current = false
    const active = document.activeElement
    if (active === null || active === document.body) {
      submitRef.current?.focus()
    }
  }, [busy])

  const cancelFocusProps = {
    onFocus: () => {
      cancelHasFocusRef.current = true
    },
    onBlur: (event: FocusEvent<HTMLButtonElement>) => {
      // Some browsers blur an element as it is removed (relatedTarget null);
      // only a move to another element clears the flag.
      if (event.relatedTarget) cancelHasFocusRef.current = false
    },
  }

  return { submitRef, cancelFocusProps }
}
