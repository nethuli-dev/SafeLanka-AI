import { useEffect } from 'react'
import { act, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { LanguageProvider } from './LanguageProvider'
import { DEFAULT_LANGUAGE, isLanguage, LANGUAGE_STORAGE_KEY, LANGUAGES, type Language } from './languages'
import { mergeWithFallback, resolveMessages, type Messages, type PartialMessages } from './messages'
import { readSavedLanguage } from './storage'
import { en } from './messages/en'
import { si } from './messages/si'
import { ta } from './messages/ta'
import { useI18n } from './useI18n'

afterEach(() => {
  window.localStorage.clear()
  document.documentElement.lang = 'en'
})

let setLanguage: (language: Language) => void = () => {}

/** Shows the current language and one translated text; exposes setLanguage. */
function Probe() {
  const i18n = useI18n()
  // In an effect, not during render: tests call it after act() has flushed effects.
  useEffect(() => {
    setLanguage = i18n.setLanguage
  })
  return (
    <p data-testid="probe" data-language={i18n.language}>
      {i18n.messages.languageSelector.label}
    </p>
  )
}

function renderWithProvider() {
  render(
    <LanguageProvider>
      <Probe />
    </LanguageProvider>,
  )
  return () => screen.getByTestId('probe')
}

describe('languages', () => {
  it('lists English, Sinhala and Tamil with their own names, English first', () => {
    expect(LANGUAGES).toEqual([
      { code: 'en', nativeName: 'English' },
      { code: 'si', nativeName: 'සිංහල' },
      { code: 'ta', nativeName: 'தமிழ்' },
    ])
    expect(DEFAULT_LANGUAGE).toBe('en')
  })

  it.each([['en', true], ['si', true], ['ta', true], ['EN', false], ['fr', false], ['', false], [null, false], [1, false]])(
    'isLanguage(%j) is %s',
    (value, expected) => {
      expect(isLanguage(value)).toBe(expected)
    },
  )
})

describe('LanguageProvider', () => {
  it('starts in English when nothing is saved', () => {
    const probe = renderWithProvider()

    expect(probe()).toHaveAttribute('data-language', 'en')
    expect(probe()).toHaveTextContent('Language')
    expect(document.documentElement.lang).toBe('en')
  })

  it.each([
    ['si', 'භාෂාව'],
    ['ta', 'மொழி'],
  ] as const)('switches to %s immediately, updates <html lang> and saves the choice', (code, label) => {
    const probe = renderWithProvider()

    act(() => setLanguage(code))

    expect(probe()).toHaveAttribute('data-language', code)
    expect(probe()).toHaveTextContent(label)
    expect(document.documentElement.lang).toBe(code)
    expect(window.localStorage.getItem(LANGUAGE_STORAGE_KEY)).toBe(code)
  })

  it('restores the saved language after a reload (a new provider)', () => {
    window.localStorage.setItem(LANGUAGE_STORAGE_KEY, 'ta')

    const probe = renderWithProvider()

    expect(probe()).toHaveAttribute('data-language', 'ta')
    expect(document.documentElement.lang).toBe('ta')
  })

  it.each(['fr', 'SI', '', '{"code":"si"}'])('ignores an unknown saved value (%j) and uses English', (saved) => {
    window.localStorage.setItem(LANGUAGE_STORAGE_KEY, saved)

    const probe = renderWithProvider()

    expect(probe()).toHaveAttribute('data-language', 'en')
  })

  it('switches back to English', () => {
    const probe = renderWithProvider()
    act(() => setLanguage('si'))
    act(() => setLanguage('en'))

    expect(probe()).toHaveAttribute('data-language', 'en')
    expect(document.documentElement.lang).toBe('en')
    expect(window.localStorage.getItem(LANGUAGE_STORAGE_KEY)).toBe('en')
  })

  it('ignores an invalid language passed at runtime', () => {
    const probe = renderWithProvider()

    act(() => setLanguage('fr' as Language))

    expect(probe()).toHaveAttribute('data-language', 'en')
    expect(window.localStorage.getItem(LANGUAGE_STORAGE_KEY)).toBeNull()
  })

  it('still works when localStorage is unavailable (reading and saving fail)', () => {
    vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
      throw new DOMException('denied', 'SecurityError')
    })
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new DOMException('denied', 'SecurityError')
    })

    expect(readSavedLanguage()).toBe('en')
    const probe = renderWithProvider()
    act(() => setLanguage('si'))

    expect(probe()).toHaveAttribute('data-language', 'si')
    expect(document.documentElement.lang).toBe('si')
  })

  it('reads English outside a provider, where changing the language is refused', () => {
    render(<Probe />)

    expect(screen.getByTestId('probe')).toHaveAttribute('data-language', 'en')
    expect(() => setLanguage('si')).toThrow(/outside a LanguageProvider/)
  })
})

describe('dictionaries and English fallback', () => {
  it('Sinhala and Tamil define only keys that exist in English', () => {
    const keyPaths = (value: unknown, prefix = ''): string[] =>
      typeof value === 'object' && value !== null
        ? Object.entries(value).flatMap(([key, child]) => keyPaths(child, `${prefix}${key}.`))
        : [prefix.slice(0, -1)]
    const english = new Set(keyPaths(en))

    for (const dictionary of [si, ta]) {
      expect(keyPaths(dictionary).filter((path) => !english.has(path))).toEqual([])
    }
  })

  it('resolves every language to the full English shape', () => {
    for (const { code } of LANGUAGES) {
      const messages = resolveMessages(code)
      expect(Object.keys(messages)).toEqual(Object.keys(en))
      expect(Object.keys(messages.languageSelector)).toEqual(Object.keys(en.languageSelector))
    }
  })

  it('uses English for missing, empty or wrongly typed keys', () => {
    const base = { nav: { ask: 'Ask', search: 'Search' }, count: (n: number) => `${n} results`, title: 'Title' }

    const merged = mergeWithFallback(base, {
      nav: { ask: 'අහන්න', search: '   ' }, // empty text -> English
      count: 'not a function',            // wrong kind -> English
      extra: 'ignored',                   // unknown key -> dropped
    })

    expect(merged.nav).toEqual({ ask: 'අහන්න', search: 'Search' })
    expect(merged.count(3)).toBe('3 results')
    expect(merged.title).toBe('Title')
    expect(merged).not.toHaveProperty('extra')
  })

  it('uses English for a whole missing section and for a non-object dictionary', () => {
    const base = { section: { a: 'A' } }

    expect(mergeWithFallback(base, {})).toEqual(base)
    expect(mergeWithFallback(base, null)).toEqual(base)
    expect(mergeWithFallback(base, 'oops')).toEqual(base)
  })

  it('catches misspelt or unknown keys at compile time (checked by tsc)', () => {
    const messages: Messages = resolveMessages('en')
    // @ts-expect-error -- "lable" is not a key of the English dictionary.
    expect(messages.languageSelector.lable).toBeUndefined()

    const partial = {
      languageSelector: {
        // @ts-expect-error -- a Sinhala/Tamil dictionary cannot add keys English does not have.
        lable: 'x',
      },
    } satisfies PartialMessages
    expect(partial).toBeDefined()
  })
})
