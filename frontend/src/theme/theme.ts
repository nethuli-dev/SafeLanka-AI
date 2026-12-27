/** What the user chose. "system" follows the device, and changes with it. */
export type ThemePreference = 'light' | 'dark' | 'system'

/** What is shown. */
export type Theme = 'light' | 'dark'

export const THEME_PREFERENCES: readonly ThemePreference[] = ['light', 'dark', 'system']

/** localStorage key for the user's choice; index.html reads it too, before the first paint. */
export const THEME_STORAGE_KEY = 'safelanka.theme'

export const DARK_QUERY = '(prefers-color-scheme: dark)'

/** Browser toolbar colour on phones: the colour of the top bar. */
const TOOLBAR_COLORS: Record<Theme, string> = { light: '#ffffff', dark: '#1f2937' }

export function isThemePreference(value: unknown): value is ThemePreference {
  return THEME_PREFERENCES.some((preference) => preference === value)
}

/** The saved choice, or "system". Storage can be unavailable (privacy modes): then "system". */
export function readSavedTheme(): ThemePreference {
  try {
    const saved = window.localStorage.getItem(THEME_STORAGE_KEY)
    return isThemePreference(saved) ? saved : 'system'
  } catch {
    return 'system'
  }
}

/** Save the choice; silently skipped if storage is unavailable or full (it still applies until reload). */
export function saveTheme(preference: ThemePreference): void {
  try {
    window.localStorage.setItem(THEME_STORAGE_KEY, preference)
  } catch {
    // Not saved; nothing else to do.
  }
}

export function systemPrefersDark(): boolean {
  return window.matchMedia?.(DARK_QUERY).matches ?? false
}

/** Show `theme` on the whole page (index.css reads data-theme). */
export function applyTheme(theme: Theme): void {
  document.documentElement.dataset.theme = theme
  document.querySelector('meta[name="theme-color"]')?.setAttribute('content', TOOLBAR_COLORS[theme])
}
