import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import indexHtml from '../../index.html?raw'
import App from '../App'
import { getHealth } from '../api/health'
import { LANGUAGE_STORAGE_KEY, LANGUAGES } from '../i18n/languages'
import { resolveMessages } from '../i18n/messages'
import { DARK_QUERY, THEME_STORAGE_KEY } from './theme'

vi.mock('../api/ask', () => ({ askQuestion: vi.fn() }))
vi.mock('../api/health', () => ({ getHealth: vi.fn() }))
vi.mock('../api/search', () => ({ searchKnowledgeBase: vi.fn() }))
vi.mock('../api/documents', () => ({ uploadDocument: vi.fn() }))

/** jsdom has no matchMedia: a device whose colour setting the test can change. */
function fakeDevice(initiallyDark: boolean) {
  let dark = initiallyDark
  const listeners = new Set<() => void>()
  vi.stubGlobal('matchMedia', (query: string) => ({
    get matches() {
      return query === DARK_QUERY && dark
    },
    addEventListener: (_type: string, listener: () => void) => listeners.add(listener),
    removeEventListener: (_type: string, listener: () => void) => listeners.delete(listener),
  }))
  return {
    listeners,
    setDark(next: boolean) {
      dark = next
      act(() => listeners.forEach((listener) => listener()))
    },
  }
}

const shownTheme = () => document.documentElement.dataset.theme
const openApp = (path = '/') =>
  render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  )
const option = (name: string) => screen.getByRole('radio', { name })

beforeEach(() => {
  vi.mocked(getHealth).mockReset().mockResolvedValue({ status: 'healthy', application: 'SafeLanka AI' })
})

afterEach(() => {
  vi.unstubAllGlobals()
  window.localStorage.clear()
  delete document.documentElement.dataset.theme
  document.documentElement.lang = 'en'
})

describe('theme selector', () => {
  it('starts with System, and offers Light, Dark and System as one labelled group', () => {
    openApp()
    const group = screen.getByRole('group', { name: 'Theme' })
    expect(within(group).getAllByRole('radio').map((radio) => (radio as HTMLInputElement).value)).toEqual(['light', 'dark', 'system'])
    expect(option('System')).toBeChecked()
    expect(shownTheme()).toBe('light') // no device setting in this test
  })

  it('applies a choice at once, saves it and restores it after a reload', async () => {
    fakeDevice(false)
    const user = userEvent.setup()
    const first = openApp()

    await user.click(option('Dark'))
    expect(shownTheme()).toBe('dark')
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBe('dark')

    first.unmount()
    delete document.documentElement.dataset.theme
    openApp('/about')
    expect(shownTheme()).toBe('dark')
    expect(option('Dark')).toBeChecked()

    await user.click(option('Light'))
    expect(shownTheme()).toBe('light')
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBe('light')
  })

  it('System follows the device while the page is open; an explicit choice does not', async () => {
    const device = fakeDevice(true)
    const user = userEvent.setup()
    const view = openApp()
    expect(shownTheme()).toBe('dark')

    device.setDark(false)
    expect(shownTheme()).toBe('light')

    await user.click(option('Light'))
    device.setDark(true)
    expect(shownTheme()).toBe('light')

    await user.click(option('System'))
    expect(shownTheme()).toBe('dark')

    view.unmount()
    expect(device.listeners.size).toBe(0)
  })

  it('ignores an unknown saved value, and still works when storage is blocked', async () => {
    window.localStorage.setItem(THEME_STORAGE_KEY, 'purple')
    const first = openApp()
    expect(option('System')).toBeChecked()
    first.unmount()

    vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
      throw new Error('blocked')
    })
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new Error('blocked')
    })
    openApp()
    await userEvent.setup().click(option('Dark'))
    expect(shownTheme()).toBe('dark')
  })

  it.each(LANGUAGES.map(({ code }) => code))('%s: the group and its choices are named in the language', (code) => {
    window.localStorage.setItem(LANGUAGE_STORAGE_KEY, code)
    const t = resolveMessages(code).theme
    openApp()
    expect(screen.getByRole('group', { name: t.label })).toBeInTheDocument()
    for (const name of [t.light, t.dark, t.system]) expect(option(name)).toBeInTheDocument()
  })

  it('is in the mobile menu too, in step with the one in the top bar', async () => {
    const user = userEvent.setup()
    openApp()
    await user.click(screen.getByRole('button', { name: 'Open menu' }))
    const menu = document.getElementById('mobile-navigation')!

    await user.click(within(menu).getByRole('radio', { name: 'Dark' }))

    expect(document.getElementById('mobile-navigation')).toBe(menu) // choosing a theme does not close the menu
    const dark = screen.getAllByRole('radio', { name: 'Dark' })
    expect(dark).toHaveLength(2)
    for (const radio of dark) expect(radio).toBeChecked()
  })

  it('keeps the typed question', async () => {
    const user = userEvent.setup()
    openApp('/ask')
    await user.type(screen.getByRole('textbox', { name: 'Your question' }), 'My question')
    await user.click(option('Dark'))
    expect(screen.getByRole('textbox', { name: 'Your question' })).toHaveValue('My question')
  })
})

describe('script in index.html that sets the theme before the first paint', () => {
  const page = new DOMParser().parseFromString(indexHtml, 'text/html')
  const script = page.querySelector('head script:not([src])')!.textContent
  const toolbar = () => document.querySelector('meta[name="theme-color"]')

  beforeEach(() => {
    document.head.append(page.querySelector('meta[name="theme-color"]')!.cloneNode())
  })
  afterEach(() => toolbar()?.remove())

  it.each([
    [null, false],
    [null, true],
    ['light', true],
    ['dark', false],
    ['system', true],
    ['system', false],
    ['purple', true],
  ])('saved %s, dark device %s: the app then shows the same theme and toolbar colour', (saved, dark) => {
    fakeDevice(dark)
    if (saved) window.localStorage.setItem(THEME_STORAGE_KEY, saved)

    new Function(script)()
    const before = [shownTheme(), toolbar()!.getAttribute('content')]
    expect(before[0]).toBe(saved === 'light' || saved === 'dark' ? saved : dark ? 'dark' : 'light')

    openApp()
    expect([shownTheme(), toolbar()!.getAttribute('content')]).toEqual(before)
  })
})
