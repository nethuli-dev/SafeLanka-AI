import { useContext } from 'react'

import { I18nContext, type I18nContextValue } from './context'

/** The current interface language, its text (`messages`) and `setLanguage`. */
export function useI18n(): I18nContextValue {
  return useContext(I18nContext)
}
