import { createContext } from 'react'

import { DEFAULT_LANGUAGE, type Language } from './languages'
import { resolveMessages, type Messages } from './messages'

export interface I18nContextValue {
  language: Language
  messages: Messages
  setLanguage: (language: Language) => void
}

/**
 * Outside a LanguageProvider (e.g. a component rendered alone in a test) the
 * app reads English. Changing the language there is a programming error.
 */
export const I18nContext = createContext<I18nContextValue>({
  language: DEFAULT_LANGUAGE,
  messages: resolveMessages(DEFAULT_LANGUAGE),
  setLanguage: () => {
    throw new Error('setLanguage was called outside a LanguageProvider.')
  },
})
