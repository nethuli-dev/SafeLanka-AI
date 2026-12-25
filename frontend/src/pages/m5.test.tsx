import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { AxiosRequestConfig } from 'axios'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import App from '../App'
import { apiClient } from '../api/client'
import type { AskResponse } from '../api/types'
import { LANGUAGE_STORAGE_KEY, type Language } from '../i18n/languages'
import type { Messages } from '../i18n/messages'
import { en } from '../i18n/messages/en'
import { si } from '../i18n/messages/si'
import { ta } from '../i18n/messages/ta'

// M5: malformed HTTP 200 bodies through the real API client, the topic picker and the how-it-works steps.

const DICTIONARIES: Record<Language, Messages> = { en, si, ta }
const LANGUAGES = ['en', 'si', 'ta'] as const

/** Answers each endpoint with `bodies[url]` as an HTTP 200; /health is always healthy. */
function serve(bodies: Record<string, unknown>) {
  return vi.spyOn(apiClient, 'request').mockImplementation(async (config: AxiosRequestConfig) => {
    if (config.url === '/health') return { data: { status: 'healthy', application: 'SafeLanka AI' } }
    if (config.url && config.url in bodies) return { data: bodies[config.url] }
    throw new Error(`unexpected request to ${config.url}`)
  })
}

function setup(language: Language, path = '/') {
  window.localStorage.setItem(LANGUAGE_STORAGE_KEY, language)
  const user = userEvent.setup()
  render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  )
  const t = DICTIONARIES[language]
  const box = () => screen.getByRole('textbox', { name: t.ask.questionLabel })
  return { user, t, box }
}

const askRequests = (spy: ReturnType<typeof serve>) => spy.mock.calls.filter(([config]) => config.url === '/api/ask')

beforeEach(() => {
  vi.stubEnv('VITE_ENABLE_DOCUMENT_UPLOAD', 'false')
})

afterEach(() => {
  vi.restoreAllMocks()
  vi.unstubAllEnvs()
  window.localStorage.clear()
  document.documentElement.lang = 'en'
})

describe('malformed successful responses (HTTP 200)', () => {
  const BAD_BODIES: [string, unknown][] = [
    ['an empty body', ''],
    ['null', null],
    ['text', 'OK'],
    ['a list', []],
    ['no status', { answer: 'x' }],
    ['an empty successful answer', { status: 'answered', answer: '   ', sources: [] }],
  ]

  describe.each(LANGUAGES)('Ask, in %s', (language) => {
    it.each(BAD_BODIES)('%s shows the translated error, keeps the question and shows no answer', async (_name, body) => {
      serve({ '/api/ask': body })
      const { user, t, box } = setup(language)

      await user.type(box(), 'Flood?')
      await user.click(screen.getByRole('button', { name: t.ask.submit }))

      const alert = await screen.findByRole('alert')
      expect(alert).toHaveTextContent(t.answer.errorTitle)
      expect(alert).toHaveTextContent(t.errors.invalidResponse)
      expect(screen.queryByRole('heading', { name: t.answer.aiHeading })).toBeNull()
      expect(screen.queryByText(t.answer.empty)).toBeNull()
      expect(box()).toHaveValue('Flood?')
      // The page still works: a valid reply afterwards is shown.
      serve({ '/api/ask': { status: 'answered', answer: 'Move to higher ground.', sources: [], source_ids: [], model: null, citation_status: 'missing', cited_source_ids: [], invalid_citations: [] } })
      await user.click(screen.getByRole('button', { name: t.ask.submit }))
      expect(await screen.findByText('Move to higher ground.')).toBeInTheDocument()
      expect(screen.queryByRole('alert')).toBeNull()
    })
  })

  it.each(LANGUAGES)('Search, in %s: an empty body is an error, not "no results"', async (language) => {
    serve({ '/api/search': '' })
    const { user, t } = setup(language, '/search')

    await user.type(screen.getByRole('searchbox'), 'flood')
    await user.click(screen.getByRole('button', { name: t.search.submit }))

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent(t.errors.invalidResponse)
    expect(screen.queryByText(t.searchResults.noneTitle)).toBeNull()
  })

  it('malformed fields inside a valid answer do not crash or link anything', async () => {
    const body = {
      status: 'answered',
      answer: 'Move to higher ground [1].',
      sources: [null, 'x', { source_id: 'one', filename: 7 }, { source_id: 1, filename: 'guide.pdf', page_number: 'twelve', cited: 'yes' }],
      source_ids: 'all',
      model: 42,
      citation_status: 'perfect',
      cited_source_ids: null,
      invalid_citations: 5,
      answer_language: 'xx',
      query_translated: 'maybe',
    } as unknown as AskResponse
    serve({ '/api/ask': body })
    const { user, t, box } = setup('si')

    await user.type(box(), 'ගංවතුර?')
    await user.click(screen.getByRole('button', { name: t.ask.submit }))

    const answer = await screen.findByTestId('answer-text')
    expect(answer).toHaveTextContent('Move to higher ground [1].')
    expect(within(answer).queryByRole('link')).toBeNull()
    // The unknown citation status is never shown as checked.
    expect(document.body.textContent).toContain(t.sources.check.unavailable)
    expect(document.body.textContent).not.toContain(t.sources.check.valid)
    expect(screen.getByText('guide.pdf')).toBeInTheDocument()
    expect(screen.getByText(t.sources.skipped(3))).toBeInTheDocument()
    expect(screen.queryByText(t.answerLanguage.searchedWithOriginalTitle)).toBeNull()
  })
})

describe('topic picker', () => {
  it.each(LANGUAGES)('%s: shows the five supported topics, says they are examples, and fills in (not sends) the question', async (language) => {
    const spy = serve({})
    const { user, t, box } = setup(language)

    const picker = screen.getByRole('region', { name: t.topics.heading })
    expect(picker).toHaveTextContent(t.topics.intro)
    const buttons = within(picker).getAllByRole('button')
    expect(buttons.map((button) => button.getAttribute('aria-disabled'))).toEqual(Array(5).fill('false'))
    expect(buttons).toHaveLength(5)
    // No demonstration document covers extreme heat, so it must not be offered.
    expect(within(picker).queryByRole('button', { name: t.topics.heat.title })).toBeNull()

    const tsunami = within(picker).getByRole('button', { name: t.topics.tsunami.title })
    expect(tsunami).toHaveAccessibleDescription(t.topics.tsunami.question)
    await user.click(tsunami)

    expect(box()).toHaveValue(t.topics.tsunami.question)
    expect(box()).toHaveFocus()
    expect(askRequests(spy)).toHaveLength(0)
  })

  it('replaces the typed question and clears an input error', async () => {
    serve({})
    const { user, t, box } = setup('en')
    await user.click(screen.getByRole('button', { name: t.ask.submit }))
    expect(screen.getByRole('alert')).toHaveTextContent(t.ask.emptyError)

    await user.click(screen.getByRole('button', { name: t.topics.floods.title }))

    expect(box()).toHaveValue(t.topics.floods.question)
    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('cannot change the question while it is being answered', async () => {
    let finish!: (value: { data: unknown }) => void
    const spy = vi.spyOn(apiClient, 'request').mockImplementation((config: AxiosRequestConfig) =>
      config.url === '/health'
        ? Promise.resolve({ data: { status: 'healthy' } })
        : new Promise((resolve) => (finish = resolve)),
    )
    const { user, t, box } = setup('ta')
    await user.click(screen.getByRole('button', { name: t.topics.lightning.title }))
    await user.click(screen.getByRole('button', { name: t.ask.submit }))

    const landslides = screen.getByRole('button', { name: t.topics.landslides.title })
    expect(landslides).toHaveAttribute('aria-disabled', 'true')
    await user.click(landslides)
    expect(box()).toHaveValue(t.topics.lightning.question)

    // The lightning example was sent as written, in the selected language.
    expect(askRequests(spy)[0][0].data).toEqual({ question: t.topics.lightning.question, language: 'ta' })
    finish({ data: { status: 'no_documents', answer: en.answer.statusMessages.no_documents } })
    expect(await screen.findByText(t.answer.statusMessages.no_documents)).toBeInTheDocument()
    expect(landslides).toHaveAttribute('aria-disabled', 'false')
  })

  it('every example is a single question (no advice), and the intro says nothing is monitored', () => {
    for (const t of [en, si, ta]) {
      for (const key of ['floods', 'landslides', 'lightning', 'tsunami', 'heat', 'general'] as const) {
        const question = t.topics[key].question
        expect(question).toMatch(/\?$/)
        expect(question.split('?')).toHaveLength(2) // exactly one sentence, ending in "?"
        expect(question).not.toMatch(/[.!]/)
      }
    }
    expect(en.topics.intro).toContain('does not monitor conditions or issue warnings')
  })
})

describe('Ask page layout content', () => {
  it.each(LANGUAGES)('%s: three numbered steps that keep every existing "how answers work" text', (language) => {
    serve({})
    const { t } = setup(language)

    const how = screen.getByRole('region', { name: t.ask.howHeading })
    const steps = within(how).getAllByRole('listitem')
    expect(steps).toHaveLength(3)
    expect(within(steps[0]).getByRole('heading', { level: 3 })).toHaveTextContent(t.ask.step1Title)
    expect(within(steps[1]).getByRole('heading', { level: 3 })).toHaveTextContent(t.ask.step2Title)
    expect(within(steps[2]).getByRole('heading', { level: 3 })).toHaveTextContent(t.ask.step3Title)
    for (const text of [t.ask.how1, t.ask.how2, t.ask.how3, t.ask.how4]) expect(how).toHaveTextContent(text)
  })

  it.each(LANGUAGES)('%s: the product description is in the banner and the footer, and the safety notices stay', (language) => {
    serve({})
    const { t } = setup(language)

    const banner = screen.getByRole('heading', { level: 1, name: t.ask.heading }).closest('header')!
    expect(banner).toHaveTextContent(t.layout.tagline)
    const footer = screen.getByRole('contentinfo')
    expect(footer).toHaveTextContent(t.layout.tagline)
    expect(footer).toHaveTextContent(t.footer.notReplacement)
    expect(footer).toHaveTextContent(t.footer.followOfficial)
    expect(screen.getByText(t.emergency.body)).toBeInTheDocument()
  })
})
