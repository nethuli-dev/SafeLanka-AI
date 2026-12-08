import { useRef } from 'react'
import { Outlet } from 'react-router'

import { usePageChangeFocus } from '../../hooks/usePageChangeFocus'
import { Footer } from './Footer'
import { Header } from './Header'

export function AppLayout() {
  const mainRef = useRef<HTMLElement>(null)
  usePageChangeFocus(mainRef)

  return (
    <div className="flex min-h-screen flex-col">
      <a
        href="#main-content"
        className="sr-only z-30 rounded-lg bg-white px-4 py-2 font-semibold text-brand-800 shadow focus:not-sr-only focus:fixed focus:left-4 focus:top-4"
      >
        Skip to main content
      </a>
      <Header />
      <main ref={mainRef} id="main-content" tabIndex={-1} className="mx-auto w-full max-w-6xl flex-1 px-4 py-8 sm:px-6 sm:py-10">
        <Outlet />
      </main>
      <Footer />
    </div>
  )
}
