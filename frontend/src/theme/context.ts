import { createContext, useContext } from 'react'

import type { ThemePreference } from './theme'

export interface ThemeContextValue {
  preference: ThemePreference
  setPreference: (preference: ThemePreference) => void
}

/** Outside a ThemeProvider (a component rendered alone in a test) choosing a theme is a programming error. */
export const ThemeContext = createContext<ThemeContextValue>({
  preference: 'system',
  setPreference: () => {
    throw new Error('setPreference was called outside a ThemeProvider.')
  },
})

export function useTheme(): ThemeContextValue {
  return useContext(ThemeContext)
}
