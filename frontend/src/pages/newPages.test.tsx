import { cleanup, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import App from '../App'
import { askQuestion } from '../api/ask'
import { getHealth } from '../api/health'
import { searchKnowledgeBase } from '../api/search'
import { LANGUAGE_STORAGE_KEY, type Language } from '../i18n/languages'
import { resolveMessages } from '../i18n/messages'
import { CATALOGUE, GUIDE } from '../lib/documentCatalogue'
import { photoFiles, PHOTOS, type PhotoName } from '../lib/photos'
import { topicFromState, TOPICS } from '../lib/topics'

vi.mock('../api/ask', () => ({ askQuestion: vi.fn() }))
vi.mock('../api/health', () => ({ getHealth: vi.fn() }))
vi.mock('../api/search', () => ({ searchKnowledgeBase: vi.fn() }))
vi.mock('../api/documents', () => ({ uploadDocument: vi.fn() }))

const CODES = ['en', 'si', 'ta'] as const

beforeEach(() => {
  vi.stubEnv('VITE_ENABLE_DOCUMENT_UPLOAD', 'false')
  vi.mocked(getHealth).mockReset().mockResolvedValue({ status: 'healthy', application: 'SafeLanka AI' })
  vi.mocked(askQuestion).mockReset()
  vi.mocked(searchKnowledgeBase).mockReset()
})

afterEach(() => {
  vi.unstubAllEnvs()
  window.localStorage.clear()
  document.documentElement.lang = 'en'
})

function setup(path: string | { pathname: string; state: unknown }, language: Language = 'en') {
  window.localStorage.setItem(LANGUAGE_STORAGE_KEY, language)
  render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  )
  return { user: userEvent.setup(), t: resolveMessages(language) }
}

const questionBox = (t: ReturnType<typeof resolveMessages>) => screen.getByRole('textbox', { name: t.ask.questionLabel })

describe('Home', () => {
  it.each(CODES)('%s: leads to the Ask page and the Knowledge Library, and says where answers come from', (language) => {
    const { t } = setup('/', language)
    const main = within(screen.getByRole('main'))
    expect(main.getByRole('link', { name: t.home.askButton })).toHaveAttribute('href', '/ask')
    expect(main.getByRole('link', { name: t.home.libraryButton })).toHaveAttribute('href', '/search')
    expect(main.getByText(t.home.sourcesNote)).toBeInTheDocument()
    expect(main.getByText(t.emergency.body)).toBeInTheDocument()
  })

  it.each(CODES)('%s: a common question opens in the question box, and nothing is sent', async (language) => {
    const { user, t } = setup('/', language)
    const { title } = t.home.cards.landslides
    const { question } = t.topics.landslides

    await user.click(screen.getByRole('link', { name: `${title}: ${question}` }))

    expect(screen.getByRole('heading', { level: 1, name: t.ask.heading })).toHaveFocus()
    expect(questionBox(t)).toHaveValue(question)
    expect(askQuestion).not.toHaveBeenCalled()
  })

  it.each(CODES)('%s: each hazard card has a photo, a description and a link that opens its own question', async (language) => {
    for (const key of ['floods', 'landslides', 'lightning', 'tsunami'] as const) {
      const { user, t } = setup('/', language)
      const region = within(screen.getByRole('region', { name: t.home.topicsHeading }))
      expect(region.getAllByRole('listitem')).toHaveLength(4)
      const { title, text } = t.home.cards[key]
      expect(region.getByRole('heading', { level: 3, name: `${title}: ${t.topics[key].question}` })).toBeInTheDocument()
      expect(region.getByText(text)).toBeInTheDocument()
      expect(region.getByRole('img', { name: t.home.photos[key] })).toHaveAttribute('loading', 'lazy')

      await user.click(region.getByRole('link', { name: `${title}: ${t.topics[key].question}` }))
      expect(questionBox(t)).toHaveValue(t.topics[key].question)
      cleanup()
    }
    expect(askQuestion).not.toHaveBeenCalled()
  })

  it.each(CODES)('%s: the preparedness section links only to existing pages and the kit question', async (language) => {
    const { user, t } = setup('/', language)
    const region = within(screen.getByRole('region', { name: t.home.prepareHeading }))
    const { kit, plan, guide, library } = t.home.prepare
    expect(region.getAllByRole('link')).toHaveLength(4)
    expect(region.getByRole('link', { name: plan.title })).toHaveAttribute('href', '/guide#guide-general')
    expect(region.getByRole('link', { name: guide.title })).toHaveAttribute('href', '/guide')
    expect(region.getByRole('link', { name: library.title })).toHaveAttribute('href', '/search')

    await user.click(region.getByRole('link', { name: kit.title }))
    expect(questionBox(t)).toHaveValue(t.topics.general.question)
    expect(askQuestion).not.toHaveBeenCalled()
  })

  it('the family plan link focuses that section of the guide', async () => {
    const scrollIntoView = vi.fn()
    Element.prototype.scrollIntoView = scrollIntoView
    const { user, t } = setup('/')
    await user.click(screen.getByRole('link', { name: t.home.prepare.plan.title }))
    expect(screen.getByRole('heading', { level: 2, name: t.topics.general.title })).toHaveFocus()
    expect(scrollIntoView.mock.contexts).toEqual([document.getElementById('guide-general')])
  })

  it('every photo is stored with the app in both formats, and only the first loads at once', () => {
    setup('/')
    const images = screen.getAllByRole('img').filter((image) => image.tagName === 'IMG')
    expect(images).toHaveLength(Object.keys(PHOTOS).length)
    expect(images.map((image) => image.getAttribute('loading'))).toEqual(['eager', ...Array(images.length - 1).fill('lazy')])
    for (const name of Object.keys(PHOTOS) as PhotoName[]) {
      for (const format of ['avif', 'webp'] as const) {
        const files = photoFiles(name, format)
        expect(files.length, `${name} ${format}`).toBeGreaterThanOrEqual(2)
        expect(files.at(-1)?.width).toBe(PHOTOS[name].width)
        for (const { url } of files) expect(url).not.toMatch(/^(https?:)?\/\//)
      }
    }
  })

  it('credits every photo with its author, source and licence, and says the photos are not current conditions', () => {
    const { t } = setup('/')
    const credits = screen.getByText(t.home.photoCredits).closest('details')!
    expect(credits).toHaveTextContent(/do not show current conditions/)
    expect(credits).toHaveTextContent(/cropped and resized/)
    for (const { title, author, licence, licenceUrl, page } of Object.values(PHOTOS)) {
      const item = [...credits.querySelectorAll('li')].find((li) => li.querySelector('a')?.getAttribute('href') === page)
      expect(item, title).toHaveTextContent(author)
      expect(item).toHaveTextContent(licence)
      if (licenceUrl) expect(item?.querySelector(`a[href="${licenceUrl}"]`)).not.toBeNull()
      else expect(licence).toBe('Public domain')
    }
  })

  it('an opened question follows the language until it is edited; edited text never changes', async () => {
    const { user, t } = setup('/')
    await user.click(screen.getByRole('link', { name: `${t.home.cards.floods.title}: ${t.topics.floods.question}` }))
    const selector = () => screen.getAllByRole('combobox')[0]
    const si = resolveMessages('si')
    const ta = resolveMessages('ta')

    await user.selectOptions(selector(), 'si')
    expect(questionBox(si)).toHaveValue(si.topics.floods.question)

    await user.type(questionBox(si), ' extra')
    await user.selectOptions(selector(), 'ta')
    expect(questionBox(ta)).toHaveValue(`${si.topics.floods.question} extra`)
  })
})

describe('a topic passed to the Ask page', () => {
  it.each([null, undefined, 'floods', {}, { topic: 'heat' }, { topic: 'heading' }, { topic: 'constructor' }, { topic: 3 }])(
    'ignores a state that is not an offered topic: %j',
    (state) => {
      expect(topicFromState(state)).toBeNull()
      const { t } = setup({ pathname: '/ask', state })
      expect(questionBox(t)).toHaveValue('')
    },
  )

  it('keeps the typed question when the menu link of the open page is chosen again', async () => {
    const { user, t } = setup('/ask')
    await user.type(questionBox(t), 'My question')
    await user.click(within(screen.getAllByRole('navigation', { name: 'Main' })[0]).getByRole('link', { name: t.layout.nav.ask }))
    expect(questionBox(t)).toHaveValue('My question')
  })
})

describe('Knowledge Library documents', () => {
  it.each(CODES)('%s: lists each prepared document with its real publisher and origin, and says it cannot tell what is loaded', (language) => {
    const { t } = setup('/search', language)
    const region = screen.getByRole('region', { name: t.library.heading })
    expect(region).toHaveTextContent(t.library.intro)
    const items = within(region).getAllByRole('listitem')
    expect(items).toHaveLength(CATALOGUE.length)
    CATALOGUE.forEach((document, index) => {
      const item = within(items[index])
      expect(item.getByRole('heading', { level: 3, name: document.title })).toHaveAttribute('lang', 'en')
      expect(item.getByText(document.publisher)).toBeInTheDocument()
      expect(item.getByText(t.sources.origin[document.origin])).toBeInTheDocument()
      expect(item.getByText(t.topics[document.topic].title)).toBeInTheDocument()
      expect(item.getByText(t.library.pages(document.pages))).toBeInTheDocument()
      const link = item.getByRole('link')
      expect(link).toHaveAttribute('href', document.url)
      expect(link).toHaveAttribute('rel', 'noopener noreferrer')
      expect(link).toHaveAccessibleName(`${t.library.openOriginal}: ${document.title} (${t.common.newTab})`)
    })
    expect(searchKnowledgeBase).not.toHaveBeenCalled()
  })

  it('links to the upload page only when uploads are turned on', () => {
    setup('/search')
    expect(screen.queryByRole('link', { name: 'Add a document' })).toBeNull()
  })

  it('links to the upload page when uploads are turned on', () => {
    vi.stubEnv('VITE_ENABLE_DOCUMENT_UPLOAD', 'true')
    setup('/search')
    expect(screen.getByRole('link', { name: 'Add a document' })).toHaveAttribute('href', '/documents')
  })
})

describe('Preparedness Guide', () => {
  it.each(CODES)('%s: every topic shows what is covered, the page, and who published it', (language) => {
    const { t } = setup('/guide', language)
    expect(screen.getByText(t.guide.limitsBody)).toBeInTheDocument()

    for (const { key } of TOPICS) {
      const section = screen.getByRole('region', { name: t.topics[key].title })
      const texts: Record<string, string> = t.guide.topics[key]
      expect(Object.keys(texts).sort()).toEqual(GUIDE[key].map((entry) => entry.key as string).sort())
      const lines = within(section).getAllByRole('listitem')
      expect(lines).toHaveLength(GUIDE[key].length)
      GUIDE[key].forEach((entry, index) => {
        expect(lines[index]).toHaveTextContent(texts[entry.key])
        expect(lines[index]).toHaveTextContent(t.guide.pages(entry.from, entry.to ?? entry.from))
        const document = CATALOGUE.find(({ id }) => id === entry.document)!
        expect(entry.to ?? entry.from).toBeLessThanOrEqual(document.pages)
        expect(section).toHaveTextContent(document.publisher)
        expect(section).toHaveTextContent(t.sources.origin[document.origin])
      })
      expect(screen.getByRole('link', { name: t.topics[key].title })).toHaveAttribute('href', `#${section.id}`)
    }
  })

  it('opens a topic question on the Ask page without sending it', async () => {
    const { user, t } = setup('/guide')
    await user.click(screen.getByRole('link', { name: `Ask about this: ${t.topics.tsunami.question}` }))
    expect(questionBox(t)).toHaveValue(t.topics.tsunami.question)
    expect(askQuestion).not.toHaveBeenCalled()
  })

  it('marks only the NBRO document as published in Sri Lanka', () => {
    expect(CATALOGUE.filter(({ origin }) => origin === 'sri_lanka').map(({ id }) => id)).toEqual(['nbroLandslide'])
  })
})

describe('About', () => {
  it.each(CODES)('%s: explains the method and states the language and monitoring limits', (language) => {
    const { t } = setup('/about', language)
    const steps = within(screen.getByRole('region', { name: t.about.howHeading })).getAllByRole('listitem')
    expect(steps.map((step) => step.textContent)).toEqual([t.about.how1, t.about.how2, t.about.how3, t.about.how4])
    const languages = screen.getByRole('region', { name: t.about.languagesHeading })
    expect(languages).toHaveTextContent(t.about.languages1)
    expect(languages).toHaveTextContent(t.about.languages2)
    expect(screen.getByText(t.about.limit1)).toBeInTheDocument()
  })

  it('states the facts plainly in English', () => {
    const t = resolveMessages('en').about
    expect(t.languages1).toMatch(/documents are in English/)
    expect(t.languages2).toMatch(/machine-assisted.*Neither has been independently reviewed/)
    expect(t.limit1).toMatch(/does not monitor.*does not issue warnings/)
    expect(t.description).toMatch(/not an official service/)
  })
})

describe('answers', () => {
  it.each(CODES)('%s: an answer has an introduction and a separate safety section with the disclaimer', async (language) => {
    vi.mocked(askQuestion).mockResolvedValue({
      answer: 'Test answer [1].',
      status: 'answered',
      sources: [{ source_id: 1, filename: 'test.pdf', page_number: 2, document_id: 'd', cited: true }],
      source_ids: [1],
      model: 'test-model',
      citation_status: 'valid',
      cited_source_ids: [1],
      invalid_citations: [],
    })
    const { user, t } = setup('/ask', language)
    await user.type(questionBox(t), 'Q?')
    await user.click(screen.getByRole('button', { name: t.ask.submit }))

    expect(await screen.findByText(t.answer.intro)).toBeInTheDocument()
    const safety = screen.getByRole('region', { name: t.answer.safetyHeading })
    expect(safety).toHaveTextContent(t.answer.disclaimer)
    expect(screen.getByTestId('answer-text')).not.toContainElement(safety)
  })
})
