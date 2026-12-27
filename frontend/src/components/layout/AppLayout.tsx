import { useRef } from 'react'
import { Outlet } from 'react-router'

import { usePageChangeFocus } from '../../hooks/usePageChangeFocus'
import { useI18n } from '../../i18n/useI18n'
import { ApiStatus } from './ApiStatus'
import { Footer } from './Footer'
import { Header } from './Header'
import { Sidebar } from './Sidebar'

export function AppLayout() {
  const mainRef = useRef<HTMLElement>(null)
  const { messages } = useI18n()
  usePageChangeFocus(mainRef)

  return (
    <div className="min-h-screen lg:grid lg:grid-cols-[16.5rem_minmax(0,1fr)]">
      <a
        href="#main-content"
        className="sr-only z-30 rounded-lg bg-surface px-4 py-2 font-semibold text-accent-ink shadow focus:not-sr-only focus:fixed focus:left-4 focus:top-4"
      >
        {messages.layout.skipToContent}
      </a>
      <Sidebar />
      <div className="flex min-h-screen min-w-0 flex-col">
        <Header>
          <ApiStatus />
        </Header>
        <main ref={mainRef} id="main-content" tabIndex={-1} className="flex-1 px-4 py-8 outline-none sm:px-6 lg:px-8 lg:py-10">
          <div className="mx-auto w-full max-w-5xl">
            <Outlet />
          </div>
        </main>
        <Footer />
      </div>
    </div>
  )
}
