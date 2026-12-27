import { useId } from 'react'
import { Languages } from 'lucide-react'

import { cn } from '../../lib/cn'
import { isLanguage, LANGUAGES } from '../../i18n/languages'
import { useI18n } from '../../i18n/useI18n'

/**
 * Interface language picker: a native <select>, so keyboard use (Tab, arrow
 * keys, Enter/Space), screen-reader announcement of the current choice and
 * mobile pickers all come from the browser. Each option shows the language's
 * own name and is marked with its language code, so it is read correctly.
 */
export function LanguageSelector({ className }: { className?: string }) {
  const { language, messages, setLanguage } = useI18n()
  const id = useId()

  return (
    <div className={cn('flex items-center gap-2', className)}>
      <label htmlFor={id} className="flex items-center text-soft">
        <Languages aria-hidden="true" className="size-4" />
        <span className="sr-only">{messages.languageSelector.label}</span>
      </label>
      <select
        id={id}
        value={language}
        onChange={(event) => {
          if (isLanguage(event.target.value)) setLanguage(event.target.value)
        }}
        className="min-h-9 rounded-lg border border-field bg-surface px-2 py-1.5 text-sm text-ink transition-colors hover:border-accent focus:outline-2 focus:outline-accent"
      >
        {LANGUAGES.map(({ code, nativeName }) => (
          <option key={code} value={code} lang={code}>
            {nativeName}
          </option>
        ))}
      </select>
    </div>
  )
}
