import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import App from '../../App'
import { askQuestion } from '../../api/ask'
import { getHealth } from '../../api/health'
import { LANGUAGE_STORAGE_KEY, type Language } from '../../i18n/languages'
import type { Messages } from '../../i18n/messages'
import { en } from '../../i18n/messages/en'
import { si } from '../../i18n/messages/si'
import { ta } from '../../i18n/messages/ta'

vi.mock('../../api/ask', () => ({ askQuestion: vi.fn() }))
vi.mock('../../api/health', () => ({ getHealth: vi.fn() }))

const DICTIONARIES: Record<Language, Messages> = { en, si, ta }
const LANGUAGES = ['en', 'si', 'ta'] as const

beforeEach(() => {
  vi.mocked(getHealth).mockReset().mockResolvedValue({ status: 'healthy', application: 'SafeLanka AI' })
  vi.mocked(askQuestion).mockReset()
})

afterEach(() => {
  window.localStorage.clear()
  document.documentElement.lang = 'en'
})

function openApp(language: Language, path = '/ask') {
  window.localStorage.setItem(LANGUAGE_STORAGE_KEY, language)
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  )
}

const notice = (language: Language) => screen.getByRole('region', { name: DICTIONARIES[language].privacy.title })

function expectFullNotice(language: Language) {
  for (const text of Object.values(DICTIONARIES[language].privacy)) {
    expect(within(notice(language)).getByText(text)).toBeVisible()
  }
}

describe('privacy notice', () => {
  it.each(LANGUAGES)('%s: every sentence is visible, between the question box and the Ask button', (language) => {
    openApp(language)
    const t = DICTIONARIES[language]

    expectFullNotice(language)
    const box = screen.getByRole('textbox', { name: t.ask.questionLabel })
    const submit = screen.getByRole('button', { name: t.ask.submit })
    expect(box.compareDocumentPosition(notice(language)) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(notice(language).compareDocumentPosition(submit) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    // Screen readers hear what not to include when they reach the box.
    expect(box).toHaveAccessibleDescription(expect.stringContaining(t.privacy.doNotShare))
    // It cannot be dismissed or collapsed.
    expect(within(notice(language)).queryByRole('button')).toBeNull()
  })

  it('follows every language change, keeps the typed question, and survives a reload', async () => {
    const user = userEvent.setup()
    const view = openApp('en')
    await user.type(screen.getByRole('textbox', { name: en.ask.questionLabel }), 'My question')

    let current: Language = 'en'
    for (const next of ['si', 'ta', 'en', 'ta'] as const) {
      await user.selectOptions(screen.getAllByRole('combobox')[0], next)
      await waitFor(() => expectFullNotice(next))
      expect(screen.queryByText(DICTIONARIES[current].privacy.sentToGoogle)).toBeNull()
      expect(screen.getByRole('textbox', { name: DICTIONARIES[next].ask.questionLabel })).toHaveValue('My question')
      current = next
    }

    view.unmount()
    render(
      <MemoryRouter initialEntries={['/ask']}>
        <App />
      </MemoryRouter>,
    )
    expectFullNotice('ta')
  })

  it('stays visible while a question is being answered', async () => {
    vi.mocked(askQuestion).mockReturnValue(new Promise(() => {}))
    const user = userEvent.setup()
    openApp('en')
    await user.type(screen.getByRole('textbox', { name: en.ask.questionLabel }), 'What now?')
    await user.click(screen.getByRole('button', { name: en.ask.submit }))

    expect(await screen.findByRole('button', { name: en.common.cancel })).toBeInTheDocument()
    expectFullNotice('en')
  })

  it('is not on the Search page, whose searches are not sent to Google', () => {
    openApp('en', '/search')
    expect(screen.queryByText(en.privacy.title)).toBeNull()
  })

  // jsdom has no layout: this only guards against styles that would break small screens.
  it.each(LANGUAGES)('%s: the text can wrap at any width and is never cut off', (language) => {
    openApp(language)
    const region = notice(language)
    const classes = [region, ...region.querySelectorAll('*')].map((node) => node.getAttribute('class') ?? '').join(' ')

    expect(classes).toContain('break-words')
    expect(classes).not.toMatch(/(^|\s)(\S+:)?(truncate|line-clamp\S*|whitespace-nowrap|overflow-hidden|hidden|(min-)?w-(\[|\d{2})\S*|(max-)?h-\S+)(\s|$)/)
  })
})

describe('privacy wording', () => {
  // One pattern per required fact, in each language.
  const FACTS: Record<Language, Record<keyof Messages['privacy'], RegExp[]>> = {
    en: {
      title: [/question/],
      sentToGoogle: [/sent to Google Gemini/, /excerpts from the documents may be sent/],
      googleUse: [/unpaid Gemini API/, /improve its services/, /Human reviewers may/],
      doNotShare: [/^Do not include/, /passwords/, /identification/, /confidential/, /sensitive personal/],
      translations: [/Sinhala and Tamil/, /machine/, /still need review by native speakers/],
    },
    si: {
      title: [/ප්‍රශ්නය/],
      sentToGoogle: [/Google Gemini වෙත යවනු ලැබේ/, /ලේඛන/],
      googleUse: [/නොමිලේ/, /Gemini API/, /වැඩිදියුණු/, /මානව සමාලෝචකයින්/],
      doNotShare: [/මුරපද/, /හඳුනාගැනීමේ/, /රහස්‍ය/, /සංවේදී/, /ඇතුළත් නොකරන්න\.$/],
      translations: [/සිංහල සහ දෙමළ/, /යන්ත්‍ර/, /මව් භාෂාව/, /තවමත්/],
    },
    ta: {
      title: [/கேள்வி/],
      sentToGoogle: [/Google Gemini-க்கு அனுப்பப்படுகிறது/, /ஆவணங்களிலிருந்து/],
      googleUse: [/கட்டணமற்ற/, /Gemini API/, /மேம்படுத்த/, /மனித மதிப்பாய்வாளர்களும்/],
      doNotShare: [/கடவுச்சொற்கள்/, /அடையாள/, /இரகசிய/, /உணர்திறன்/, /சேர்க்க வேண்டாம்\.$/],
      translations: [/சிங்கள மற்றும் தமிழ்/, /இயந்திர/, /தாய்மொழி/, /இன்னும்/],
    },
  }

  it.each(LANGUAGES)('%s states every required fact', (language) => {
    const privacy = DICTIONARIES[language].privacy
    for (const [key, patterns] of Object.entries(FACTS[language])) {
      for (const pattern of patterns) expect(privacy[key as keyof typeof privacy]).toMatch(pattern)
    }
  })

  it('makes no promise of privacy, anonymity or compliance', () => {
    expect(Object.values(en.privacy).join(' ')).not.toMatch(
      /guarantee|anonym|secure|complian|protect|we never|not stored|kept private/i,
    )
  })

  it.each(LANGUAGES)('%s text is clean, normalised Unicode', (language) => {
    for (const text of Object.values(DICTIONARIES[language].privacy)) {
      expect(text).toBe(text.normalize('NFC'))
      expect(text).not.toContain('\uFFFD')
    }
  })
})
