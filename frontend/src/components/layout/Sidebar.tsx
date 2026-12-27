import { Link } from 'react-router'

import { useI18n } from '../../i18n/useI18n'
import { Logo } from '../brand/Logo'
import { MainNav } from './MainNav'

/** Desktop navigation. Below the lg breakpoint the header's menu replaces it. */
export function Sidebar() {
  const t = useI18n().messages.layout
  return (
    <div className="on-dark hidden bg-nav lg:block">
      <div className="sticky top-0 flex max-h-screen flex-col gap-6 overflow-y-auto px-3 py-5">
        <Link to="/" className="rounded-lg px-3" aria-label={t.homeLink}>
          <Logo inverse />
        </Link>
        <MainNav />
      </div>
    </div>
  )
}
