import { useId } from 'react'
import { Monitor, Moon, Sun, type LucideIcon } from 'lucide-react'

import { useI18n } from '../../i18n/useI18n'
import { cn } from '../../lib/cn'
import { useTheme } from '../../theme/context'
import { THEME_PREFERENCES, type ThemePreference } from '../../theme/theme'

const ICONS: Record<ThemePreference, LucideIcon> = { light: Sun, dark: Moon, system: Monitor }

/**
 * Light, Dark or System: native radio buttons, so the arrow keys and the
 * announcement of the current choice come from the browser. `showNames` writes
 * the names next to the icons (the mobile menu has room for them).
 */
export function ThemeSelector({ showNames = false, className }: { showNames?: boolean; className?: string }) {
  const { preference, setPreference } = useTheme()
  const t = useI18n().messages.theme
  const name = useId()

  return (
    <fieldset className={cn('inline-flex rounded-lg border border-line bg-sunken p-0.5', className)}>
      <legend className="sr-only">{t.label}</legend>
      {THEME_PREFERENCES.map((option) => {
        const Icon = ICONS[option]
        const selected = option === preference
        return (
          <label
            key={option}
            title={t[option]}
            className={cn(
              'relative inline-flex min-h-8 min-w-8 cursor-pointer items-center justify-center gap-1.5 rounded-md px-2 text-sm transition-colors',
              'has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-accent',
              showNames && 'min-h-10 flex-1',
              selected ? 'bg-surface font-medium text-accent-ink shadow-sm ring-1 ring-field' : 'text-soft hover:text-ink',
            )}
          >
            <input
              type="radio"
              name={name}
              value={option}
              checked={selected}
              onChange={() => setPreference(option)}
              className="sr-only"
            />
            <Icon aria-hidden="true" className="size-4 shrink-0" />
            <span className={showNames ? undefined : 'sr-only'}>{t[option]}</span>
          </label>
        )
      })}
    </fieldset>
  )
}
