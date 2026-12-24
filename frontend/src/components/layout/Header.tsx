import { useEffect, useRef, useState } from 'react'
import { Link, NavLink, useLocation } from 'react-router'
import { Menu, X } from 'lucide-react'

import { useI18n } from '../../i18n/useI18n'
import { cn } from '../../lib/cn'
import { Logo } from '../brand/Logo'
import { LanguageSelector } from './LanguageSelector'
import { navItems } from './navigation'

function navLinkClasses({ isActive }: { isActive: boolean }) {
  return cn(
    'flex items-center gap-2 rounded-lg px-3 py-2 text-sm font-medium transition-colors',
    // The current page: a lighter fill and a cyan underline, so it is not shown by colour alone.
    isActive
      ? 'bg-white/10 text-white shadow-[inset_0_-2px_0_var(--color-cyan-400)]'
      : 'text-slate-300 hover:bg-white/5 hover:text-white',
  )
}

export function Header() {
  const { pathname } = useLocation()
  const { messages } = useI18n()
  const t = messages.layout
  const [menuOpen, setMenuOpen] = useState(false)
  const closeMenu = () => setMenuOpen(false)
  const toggleRef = useRef<HTMLButtonElement>(null)

  // Any page change (a link, Back or Forward) closes the menu. Reset during
  // render when the path changes, as React recommends, rather than in an effect.
  const [menuPathname, setMenuPathname] = useState(pathname)
  if (menuPathname !== pathname) {
    setMenuPathname(pathname)
    setMenuOpen(false)
  }

  // Escape closes the open menu and returns focus to the button that opened it.
  useEffect(() => {
    if (!menuOpen) return
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return
      setMenuOpen(false)
      toggleRef.current?.focus()
    }
    document.addEventListener('keydown', onKeyDown)
    return () => document.removeEventListener('keydown', onKeyDown)
  }, [menuOpen])

  const links = navItems().map(({ to, labelKey, icon: Icon }) => (
    <NavLink key={to} to={to} end className={navLinkClasses} onClick={closeMenu}>
      <Icon aria-hidden="true" className="size-4" />
      {t.nav[labelKey]}
    </NavLink>
  ))

  return (
    <header className="on-dark sticky top-0 z-20 border-b border-white/10 bg-navy-950 text-white">
      <div className="mx-auto flex h-16 max-w-6xl items-center justify-between gap-4 px-4 sm:px-6">
        <Link to="/" className="rounded-lg" aria-label={t.homeLink} onClick={closeMenu}>
          <Logo inverse />
        </Link>

        <div className="hidden items-center gap-3 md:flex">
          <nav aria-label={t.mainNavigation} className="flex items-center gap-1">
            {links}
          </nav>
          <LanguageSelector />
        </div>

        <button
          ref={toggleRef}
          type="button"
          className="rounded-lg p-2 text-slate-100 transition-colors hover:bg-white/10 md:hidden"
          aria-expanded={menuOpen}
          aria-controls="mobile-navigation"
          aria-label={menuOpen ? t.closeMenu : t.openMenu}
          onClick={() => setMenuOpen((open) => !open)}
        >
          {menuOpen ? <X aria-hidden="true" className="size-6" /> : <Menu aria-hidden="true" className="size-6" />}
        </button>
      </div>

      {menuOpen && (
        <div id="mobile-navigation" className="border-t border-white/10 px-4 pb-4 pt-2 md:hidden">
          <nav aria-label={t.mainNavigation} className="flex flex-col gap-1">
            {links}
          </nav>
          <LanguageSelector className="mt-2 border-t border-white/10 px-3 pt-3" />
        </div>
      )}
    </header>
  )
}
