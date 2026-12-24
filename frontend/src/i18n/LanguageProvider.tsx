import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'

import { I18nContext, type I18nContextValue } from './context'
import { isLanguage, type Language } from './languages'
import { resolveMessages } from './messages'
import { readSavedLanguage, saveLanguage } from './storage'

/**
 * Holds the interface language for the whole app: restored from localStorage
 * on load, saved on every change, and mirrored to <html lang> so browsers,
 * screen readers and fonts treat the page as English, Sinhala or Tamil.
 */
export function LanguageProvider({ children }: { children: ReactNode }) {
  const [language, setLanguageState] = useState<Language>(readSavedLanguage)

  const setLanguage = useCallback((next: Language) => {
    if (!isLanguage(next)) return
    setLanguageState(next)
    saveLanguage(next)
  }, [])

  useEffect(() => {
    document.documentElement.lang = language
  }, [language])

  const value = useMemo<I18nContextValue>(
    () => ({ language, messages: resolveMessages(language), setLanguage }),
    [language, setLanguage],
  )

  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>
}
