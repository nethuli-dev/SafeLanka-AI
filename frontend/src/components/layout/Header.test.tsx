import { useEffect } from 'react'
import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, useLocation, useNavigate, type NavigateFunction } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { Header } from './Header'
import { Sidebar } from './Sidebar'

let navigate: NavigateFunction
let currentPath = ''
/** Test-only: exposes the router's navigate (for Back and Forward) and the current path. */
function RouterProbe() {
  const routerNavigate = useNavigate()
  const { pathname } = useLocation()
  // In an effect, not during render: tests read these after act() has flushed effects.
  useEffect(() => {
    navigate = routerNavigate
    currentPath = pathname
  })
  return null
}

/** The menu's pages, in order, with uploads turned off. */
const PAGES = ['Home', 'Ask SafeLanka AI', 'Knowledge Library', 'Preparedness Guide', 'About the Project']

function setup(path = '/ask') {
  const user = userEvent.setup()
  render(
    <MemoryRouter initialEntries={[path]}>
      <Sidebar />
      <Header />
      <RouterProbe />
    </MemoryRouter>,
  )
  const toggle = () => screen.getByRole('button', { name: /menu$/ })
  const mobileMenu = () => document.getElementById('mobile-navigation')
  const desktopNav = () => screen.getAllByRole('navigation', { name: 'Main' })[0]
  return { user, toggle, mobileMenu, desktopNav }
}

beforeEach(() => {
  // Explicit, so a developer's .env.local cannot change the menu under test.
  vi.stubEnv('VITE_ENABLE_DOCUMENT_UPLOAD', 'false')
})

afterEach(() => {
  vi.unstubAllEnvs()
})

describe('Header mobile menu', () => {
  it('opens and closes with the toggle, with matching state and label', async () => {
    const { user, toggle, mobileMenu } = setup()

    expect(toggle()).toHaveAccessibleName('Open menu')
    expect(toggle()).toHaveAttribute('aria-expanded', 'false')
    expect(toggle()).toHaveAttribute('aria-controls', 'mobile-navigation')
    expect(mobileMenu()).toBeNull()

    await user.click(toggle())
    expect(toggle()).toHaveAccessibleName('Close menu')
    expect(toggle()).toHaveAttribute('aria-expanded', 'true')
    expect(within(mobileMenu()!).getAllByRole('link').map((link) => link.textContent)).toEqual(PAGES)

    await user.click(toggle())
    expect(mobileMenu()).toBeNull()
    expect(toggle()).toHaveAttribute('aria-expanded', 'false')
  })

  it('closes with Escape and returns focus to the toggle', async () => {
    const { user, toggle, mobileMenu } = setup()

    await user.click(toggle())
    await user.keyboard('{Escape}')

    expect(mobileMenu()).toBeNull()
    expect(toggle()).toHaveAttribute('aria-expanded', 'false')
    expect(toggle()).toHaveAccessibleName('Open menu')
    expect(toggle()).toHaveFocus()
  })

  it('closes with Escape pressed on a link inside the menu, returning focus to the toggle', async () => {
    const { user, toggle, mobileMenu } = setup()

    await user.click(toggle())
    within(mobileMenu()!).getByRole('link', { name: 'Knowledge Library' }).focus()
    await user.keyboard('{Escape}')

    expect(mobileMenu()).toBeNull()
    expect(toggle()).toHaveFocus()
    expect(currentPath).toBe('/ask')
  })

  it('ignores other keys while open', async () => {
    const { user, toggle, mobileMenu } = setup()
    await user.click(toggle())
    // Not Enter or Space: on the focused toggle those activate it (and close the menu by design).
    await user.keyboard('{ArrowDown}{ArrowUp}a{Shift}')
    expect(mobileMenu()).not.toBeNull()
    expect(toggle()).toHaveAttribute('aria-expanded', 'true')
  })

  it('closes when a destination is chosen, and navigates there', async () => {
    const { user, toggle, mobileMenu } = setup()

    await user.click(toggle())
    await user.click(within(mobileMenu()!).getByRole('link', { name: 'Knowledge Library' }))

    expect(currentPath).toBe('/search')
    expect(mobileMenu()).toBeNull()
    expect(toggle()).toHaveAttribute('aria-expanded', 'false')
  })

  it('closes on Back and Forward, and does not reopen when returning to the page it was opened on', async () => {
    const { user, toggle, mobileMenu } = setup('/ask')

    await user.click(within(screen.getAllByRole('navigation', { name: 'Main' })[0]).getByRole('link', { name: 'Knowledge Library' }))
    await user.click(toggle())
    expect(mobileMenu()).not.toBeNull()

    act(() => void navigate(-1))
    expect(currentPath).toBe('/ask')
    expect(mobileMenu()).toBeNull()

    act(() => void navigate(1))
    expect(currentPath).toBe('/search')
    expect(mobileMenu()).toBeNull()
  })

  it('Escape does nothing while the menu is closed', async () => {
    const { user, desktopNav } = setup()
    const askLink = within(desktopNav()).getByRole('link', { name: 'Ask SafeLanka AI' })
    askLink.focus()
    await user.keyboard('{Escape}')
    expect(askLink).toHaveFocus()
  })
})

describe('Header desktop navigation', () => {
  it('lists the pages, marks the current one and navigates without the mobile menu', async () => {
    const { user, desktopNav, mobileMenu } = setup('/ask')

    const links = within(desktopNav()).getAllByRole('link')
    expect(links.map((link) => link.textContent)).toEqual(PAGES)
    expect(within(desktopNav()).getByRole('link', { name: 'Ask SafeLanka AI' })).toHaveAttribute('aria-current', 'page')

    await user.click(within(desktopNav()).getByRole('link', { name: 'Knowledge Library' }))
    expect(currentPath).toBe('/search')
    expect(within(desktopNav()).getByRole('link', { name: 'Knowledge Library' })).toHaveAttribute('aria-current', 'page')
    expect(within(desktopNav()).getByRole('link', { name: 'Ask SafeLanka AI' })).not.toHaveAttribute('aria-current')
    expect(mobileMenu()).toBeNull()
  })

  it('keeps the home links working: the sidebar logo and the one shown on small screens', async () => {
    const { user } = setup('/search')
    const homeLinks = screen.getAllByRole('link', { name: 'SafeLanka AI home' })
    expect(homeLinks).toHaveLength(2)
    for (const link of homeLinks) {
      await user.click(within(screen.getAllByRole('navigation', { name: 'Main' })[0]).getByRole('link', { name: 'Knowledge Library' }))
      expect(currentPath).toBe('/search')
      await user.click(link)
      expect(currentPath).toBe('/')
    }
  })

  it.each([
    ['/', 'Home'],
    ['/ask', 'Ask SafeLanka AI'],
    ['/search', 'Knowledge Library'],
    ['/guide', 'Preparedness Guide'],
    ['/about', 'About the Project'],
    ['/no-such-page', 'Page not found'],
  ])('%s: the top bar names the section, without adding a second heading', (path, title) => {
    setup(path)
    expect(screen.getByTestId('section-title')).toHaveTextContent(title)
    expect(screen.queryByRole('heading')).toBeNull()
  })
})
