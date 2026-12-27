import { useCallback, useEffect, useLayoutEffect, useMemo, useState, type ReactNode } from 'react'

import { ThemeContext, type ThemeContextValue } from './context'
import { applyTheme, DARK_QUERY, readSavedTheme, saveTheme, systemPrefersDark, type ThemePreference } from './theme'

/**
 * Holds the colour theme for the whole app: restored from localStorage, saved
 * on every change and applied to <html data-theme>. With "system" it follows
 * the device, including while the page is open.
 */
export function ThemeProvider({ children }: { children: ReactNode }) {
  const [preference, setPreferenceState] = useState<ThemePreference>(readSavedTheme)
  const [systemDark, setSystemDark] = useState(systemPrefersDark)

  useEffect(() => {
    const query = window.matchMedia?.(DARK_QUERY)
    if (!query) return
    const update = () => setSystemDark(query.matches)
    query.addEventListener('change', update)
    return () => query.removeEventListener('change', update)
  }, [])

  const theme = preference === 'system' ? (systemDark ? 'dark' : 'light') : preference
  // Layout effect: applied before the browser paints the change.
  useLayoutEffect(() => applyTheme(theme), [theme])

  const setPreference = useCallback((next: ThemePreference) => {
    setPreferenceState(next)
    saveTheme(next)
  }, [])

  const value = useMemo<ThemeContextValue>(() => ({ preference, setPreference }), [preference, setPreference])
  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>
}
