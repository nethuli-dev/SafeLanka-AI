import { NavLink } from 'react-router'

import { useI18n } from '../../i18n/useI18n'
import { cn } from '../../lib/cn'
import { navItems } from './navigation'

function linkClasses({ isActive }: { isActive: boolean }) {
  return cn(
    'flex min-h-11 items-center gap-3 rounded-lg border-l-4 px-3 py-2 text-sm transition-colors',
    // The current page has a bar and heavier text as well, so it is not shown by colour alone.
    isActive
      ? 'border-teal-400 bg-white/10 font-semibold text-white'
      : 'border-transparent font-medium text-nav-ink hover:bg-white/5 hover:text-white',
  )
}

/** The page links, used in the desktop sidebar and the mobile menu (both navy). */
export function MainNav({ onNavigate }: { onNavigate?: () => void }) {
  const t = useI18n().messages.layout
  return (
    <nav aria-label={t.mainNavigation} className="flex flex-col gap-1">
      {navItems().map(({ to, labelKey, icon: Icon }) => (
        <NavLink key={to} to={to} end className={linkClasses} onClick={onNavigate}>
          <Icon aria-hidden="true" className="size-5 shrink-0" />
          {t.nav[labelKey]}
        </NavLink>
      ))}
    </nav>
  )
}
