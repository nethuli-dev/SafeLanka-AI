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
      <label htmlFor={id} className="flex items-center text-slate-300">
        <Languages aria-hidden="true" className="size-4" />
        <span className="sr-only">{messages.languageSelector.label}</span>
      </label>
      <select
        id={id}
        value={language}
        onChange={(event) => {
          if (isLanguage(event.target.value)) setLanguage(event.target.value)
        }}
        // Shown on the navy header; the options keep dark-on-light text in every browser's list.
        className="rounded-lg border border-white/25 bg-navy-900 px-2 py-1.5 text-sm text-white transition-colors hover:border-white/50 focus:outline-2 focus:outline-cyan-300"
      >
        {LANGUAGES.map(({ code, nativeName }) => (
          <option key={code} value={code} lang={code} className="bg-white text-slate-900">
            {nativeName}
          </option>
        ))}
      </select>
    </div>
  )
}
