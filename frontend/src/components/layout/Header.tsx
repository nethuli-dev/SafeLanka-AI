import { useEffect, useRef, useState, type ReactNode } from 'react'
import { Link, useLocation } from 'react-router'
import { Menu, X } from 'lucide-react'

import { useI18n } from '../../i18n/useI18n'
import { Logo } from '../brand/Logo'
import { LanguageSelector } from './LanguageSelector'
import { MainNav } from './MainNav'
import { navItems } from './navigation'
import { ThemeSelector } from './ThemeSelector'

/**
 * The top bar: the current section, language and theme. On small screens it
 * shows the logo and a menu with the pages and the same two settings.
 * `children`: the server status.
 */
export function Header({ children }: { children?: ReactNode }) {
  const { pathname } = useLocation()
  const { messages } = useI18n()
  const t = messages.layout
  const [menuOpen, setMenuOpen] = useState(false)
  const closeMenu = () => setMenuOpen(false)
  const toggleRef = useRef<HTMLButtonElement>(null)
  const section = navItems().find(({ to }) => to === pathname)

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

  return (
    <header className="sticky top-0 z-20 border-b border-line bg-surface">
      <div className="flex h-16 items-center gap-3 px-4 sm:px-6 lg:px-8">
        <button
          ref={toggleRef}
          type="button"
          className="-ml-2 rounded-lg p-2.5 text-ink transition-colors hover:bg-sunken lg:hidden"
          aria-expanded={menuOpen}
          aria-controls="mobile-navigation"
          aria-label={menuOpen ? t.closeMenu : t.openMenu}
          onClick={() => setMenuOpen((open) => !open)}
        >
          {menuOpen ? <X aria-hidden="true" className="size-6" /> : <Menu aria-hidden="true" className="size-6" />}
        </button>
        <Link to="/" className="rounded-lg lg:hidden" aria-label={t.homeLink} onClick={closeMenu}>
          <Logo />
        </Link>

        {/* The page's own h1 follows in the content, so this is not a heading. */}
        <p className="hidden min-w-0 truncate font-semibold text-ink lg:block" data-testid="section-title">
          {section ? t.nav[section.labelKey] : messages.notFound.heading}
        </p>

        <div className="ml-auto flex items-center gap-3">
          {children}
          <div className="hidden items-center gap-3 lg:flex">
            <LanguageSelector />
            <ThemeSelector />
          </div>
        </div>
      </div>

      {menuOpen && (
        <div
          id="mobile-navigation"
          className="max-h-[calc(100dvh-4rem)] overflow-y-auto border-t border-line lg:hidden"
        >
          <div className="on-dark bg-nav p-3">
            <MainNav onNavigate={closeMenu} />
          </div>
          <div className="flex flex-wrap items-center gap-3 bg-surface p-4">
            <LanguageSelector className="flex-1" />
            <ThemeSelector showNames className="flex w-full sm:w-auto" />
          </div>
        </div>
      )}
    </header>
  )
}
