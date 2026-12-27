import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import App from '../../App'
import { getHealth } from '../../api/health'
import { LanguageProvider } from '../../i18n/LanguageProvider'
import { LANGUAGE_STORAGE_KEY } from '../../i18n/languages'
import { si } from '../../i18n/messages/si'
import { Header } from './Header'
import { LanguageSelector } from './LanguageSelector'
import { Sidebar } from './Sidebar'

vi.mock('../../api/ask', () => ({ askQuestion: vi.fn() }))
vi.mock('../../api/health', () => ({ getHealth: vi.fn() }))
vi.mock('../../api/search', () => ({ searchKnowledgeBase: vi.fn() }))
vi.mock('../../api/documents', () => ({ uploadDocument: vi.fn() }))

beforeEach(() => {
  vi.stubEnv('VITE_ENABLE_DOCUMENT_UPLOAD', 'false')
  vi.mocked(getHealth).mockReset().mockResolvedValue({ status: 'healthy', application: 'SafeLanka AI' })
})

afterEach(() => {
  vi.unstubAllEnvs()
  window.localStorage.clear()
  document.documentElement.lang = 'en'
})

const LABELS = { en: 'Language', si: 'භාෂාව', ta: 'மொழி' } as const

function renderSelector() {
  render(
    <LanguageProvider>
      <LanguageSelector />
    </LanguageProvider>,
  )
  return () => screen.getByRole('combobox')
}

describe('LanguageSelector', () => {
  it('is a labelled select showing the current language, with each language in its own name', () => {
    const select = renderSelector()

    expect(select()).toHaveAccessibleName('Language')
    expect(select()).toHaveValue('en')
    const options = within(select()).getAllByRole('option')
    expect(options.map((option) => [option.textContent, (option as HTMLOptionElement).value, option.getAttribute('lang')])).toEqual([
      ['English', 'en', 'en'],
      ['සිංහල', 'si', 'si'],
      ['தமிழ்', 'ta', 'ta'],
    ])
    expect((options[0] as HTMLOptionElement).selected).toBe(true)
  })

  it.each([
    ['si', 'සිංහල'],
    ['ta', 'தமிழ்'],
  ] as const)('selecting %s applies it at once: value, label, <html lang> and storage', async (code, nativeName) => {
    const user = userEvent.setup()
    const select = renderSelector()

    await user.selectOptions(select(), nativeName)

    expect(select()).toHaveValue(code)
    expect(select()).toHaveAccessibleName(LABELS[code])
    expect(document.documentElement.lang).toBe(code)
    expect(window.localStorage.getItem(LANGUAGE_STORAGE_KEY)).toBe(code)
  })

  it('is reachable with the keyboard and changes with the keyboard', async () => {
    const user = userEvent.setup()
    const select = renderSelector()

    await user.tab()
    expect(select()).toHaveFocus()
    // jsdom does not open native pickers; selectOptions performs the keyboard/pointer choice on the focused select.
    await user.selectOptions(select(), 'ta')
    expect(select()).toHaveFocus()
    expect(select()).toHaveValue('ta')
  })

  it('shows the restored language after a reload', () => {
    window.localStorage.setItem(LANGUAGE_STORAGE_KEY, 'si')

    const select = renderSelector()

    expect(select()).toHaveValue('si')
    expect(select()).toHaveAccessibleName('භාෂාව')
  })
})

describe('Language selector in the header', () => {
  function renderHeader() {
    const user = userEvent.setup()
    render(
      <MemoryRouter>
        <LanguageProvider>
          <Sidebar />
          <Header />
        </LanguageProvider>
      </MemoryRouter>,
    )
    const toggle = () => screen.getByRole('button', { name: /menu$/ })
    const mobileMenu = () => document.getElementById('mobile-navigation')
    return { user, toggle, mobileMenu }
  }

  it('renders one selector in the desktop header area and none in the closed mobile menu', () => {
    const { mobileMenu } = renderHeader()

    const selects = screen.getAllByRole('combobox', { name: 'Language' })
    expect(selects).toHaveLength(1)
    // The desktop group is hidden below the lg breakpoint, like the sidebar with the desktop navigation.
    const desktopGroup = selects[0].closest('div.hidden')
    expect(desktopGroup).toHaveClass('lg:flex')
    expect(screen.getByRole('navigation', { name: 'Main' }).closest('div.hidden')).toHaveClass('lg:block')
    expect(mobileMenu()).toBeNull()
  })

  it('adds a selector inside the open mobile menu, below the links, kept in sync with the desktop one', async () => {
    const { user, toggle, mobileMenu } = renderHeader()

    await user.click(toggle())
    const mobileSelect = within(mobileMenu()!).getByRole('combobox', { name: 'Language' })
    const [desktopSelect] = screen.getAllByRole('combobox').filter((select) => !mobileMenu()!.contains(select))
    expect(mobileSelect.id).not.toBe(desktopSelect.id) // unique ids for both labels

    await user.selectOptions(mobileSelect, 'si')

    expect(mobileMenu()).not.toBeNull() // choosing a language does not close the menu
    expect(desktopSelect).toHaveValue('si')
    expect(within(mobileMenu()!).getByRole('combobox', { name: 'භාෂාව' })).toHaveValue('si')
    // M3: the menu links follow the selected language (exact Sinhala labels).
    expect(within(mobileMenu()!).getAllByRole('link').map((link) => link.textContent)).toEqual([
      si.layout.nav.home,
      si.layout.nav.ask,
      si.layout.nav.search,
      si.layout.nav.guide,
      si.layout.nav.about,
    ])
    expect(document.documentElement.lang).toBe('si')
  })
})

describe('Language selection in the whole app', () => {
  it('starts in English and keeps the choice across a reload', async () => {
    const user = userEvent.setup()
    const first = render(
      <MemoryRouter>
        <App />
      </MemoryRouter>,
    )
    expect(document.documentElement.lang).toBe('en')

    await user.selectOptions(screen.getAllByRole('combobox', { name: 'Language' })[0], 'ta')
    expect(document.documentElement.lang).toBe('ta')
    first.unmount()
    document.documentElement.lang = 'en'

    render(
      <MemoryRouter initialEntries={['/search']}>
        <App />
      </MemoryRouter>,
    )
    expect(document.documentElement.lang).toBe('ta')
    expect(screen.getAllByRole('combobox', { name: 'மொழி' })[0]).toHaveValue('ta')
    expect(await screen.findByRole('heading', { level: 1 })).toBeInTheDocument() // routes still render
  })
})
