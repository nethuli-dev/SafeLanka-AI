import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ReactNode } from 'react'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import App from '../App'
import { askQuestion } from '../api/ask'
import { ApiError, toApiError } from '../api/errors'
import { getHealth } from '../api/health'
import { SEARCH_MESSAGES, type AskResponse, type AskStatus, type CitationStatus, type SearchResponse } from '../api/types'
import { AnswerPanel } from '../components/ask/AnswerPanel'
import { UploadStatusPanel } from '../components/documents/UploadStatusPanel'
import { SearchResultsPanel } from '../components/search/SearchResultsPanel'
import type { AskState } from '../hooks/useAskQuestion'
import type { UploadState } from '../hooks/useDocumentUpload'
import type { SearchState } from '../hooks/useSearch'
import { LanguageProvider } from './LanguageProvider'
import { CATALOGUE } from '../lib/documentCatalogue'
import { PHOTOS } from '../lib/photos'
import { LANGUAGE_STORAGE_KEY, type Language } from './languages'
import type { Messages } from './messages'
import { en } from './messages/en'
import { si } from './messages/si'
import { ta } from './messages/ta'

vi.mock('../api/ask', () => ({ askQuestion: vi.fn() }))
vi.mock('../api/health', () => ({ getHealth: vi.fn() }))
vi.mock('../api/search', () => ({ searchKnowledgeBase: vi.fn() }))
vi.mock('../api/documents', () => ({ uploadDocument: vi.fn() }))

const DICTIONARIES: Record<Language, Messages> = { en, si, ta }
const LANGUAGE_CODES = ['en', 'si', 'ta'] as const
const TRANSLATED = ['si', 'ta'] as const

beforeEach(() => {
  vi.stubEnv('VITE_ENABLE_DOCUMENT_UPLOAD', 'false')
  vi.mocked(getHealth).mockReset().mockResolvedValue({ status: 'healthy', application: 'SafeLanka AI' })
  vi.mocked(askQuestion).mockReset()
})

afterEach(() => {
  vi.unstubAllEnvs()
  window.localStorage.clear()
  document.documentElement.lang = 'en'
})

function saveLanguageChoice(language: Language) {
  window.localStorage.setItem(LANGUAGE_STORAGE_KEY, language)
}

function renderApp(path: string, language: Language) {
  saveLanguageChoice(language)
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  )
}

function renderIn(language: Language, ui: ReactNode) {
  saveLanguageChoice(language)
  return render(
    <MemoryRouter>
      <LanguageProvider>{ui}</LanguageProvider>
    </MemoryRouter>,
  )
}

// --- Finding English left in a Sinhala or Tamil page ----------------------------------------

/** Latin text allowed in Sinhala and Tamil pages: names, units, file names and test data. */
const ALLOWED_LATIN = [
  'SafeLanka AI', 'SafeLanka', 'English', // the product name; the language selector's own name for English
  'AI', 'PDF', 'OCR', 'MB', 'KB', '.pdf',
  'Google Gemini', 'Gemini API', 'Google', // service names in the privacy notice
  // Proper names on the Library, Guide and About pages: the documents' own titles and publishers, and technologies.
  ...CATALOGUE.flatMap(({ title, publisher }) => [title, publisher]),
  // Photo credits on the homepage: titles, authors and licences exactly as published.
  ...Object.values(PHOTOS).flatMap(({ title, author, licence }) => [title, author, licence]),
  'NBRO', 'RAG', 'Google Gemini',
  'React, TypeScript, Vite, Tailwind CSS', 'Python, FastAPI', 'Qdrant, multilingual-e5-small',
  'flood_guide.pdf', 'landslide_guide.pdf', 'guide.pdf',
]

/** Every piece of text a user sees or hears: text, accessible names, placeholders and the tab title. */
function userFacingText(container: HTMLElement = document.body): string {
  const parts = [container.textContent ?? '', document.title]
  for (const element of container.querySelectorAll('*')) {
    for (const attribute of ['aria-label', 'placeholder', 'title', 'alt']) {
      const value = element.getAttribute(attribute)
      if (value) parts.push(value)
    }
  }
  return parts.join('\n')
}

function englishWords(container?: HTMLElement): string[] {
  let text = userFacingText(container)
  for (const allowed of [...ALLOWED_LATIN].sort((a, b) => b.length - a.length)) text = text.split(allowed).join(' ')
  return text.match(/[A-Za-z]{2,}/g) ?? []
}

// --- Fixtures ---------------------------------------------------------------------------------

const SI_ANSWER = 'උස් ස්ථානයකට යන්න [1]. ආරක්ෂිතව සිටින්න [2].'

function askResponse(overrides: Partial<AskResponse> = {}): AskResponse {
  return {
    answer: SI_ANSWER,
    status: 'answered',
    sources: [
      { source_id: 1, filename: 'flood_guide.pdf', page_number: 4, document_id: 'd1', cited: true },
      { source_id: 2, filename: 'landslide_guide.pdf', page_number: null, document_id: 'd2', cited: true },
    ],
    source_ids: [1, 2],
    model: 'test-model',
    citation_status: 'valid',
    cited_source_ids: [1, 2],
    invalid_citations: [],
    ...overrides,
  }
}

const NOT_ANSWERED: Exclude<AskStatus, 'answered'>[] = [
  'no_documents',
  'no_relevant_evidence',
  'evidence_too_large',
  'insufficient_evidence',
]

function notAnswered(status: Exclude<AskStatus, 'answered'>): AskResponse {
  // The backend's own fixed English message for the status.
  return askResponse({
    status,
    answer: en.answer.statusMessages[status],
    sources: [],
    source_ids: [],
    citation_status: null,
    cited_source_ids: [],
  })
}

const QUESTION = 'ගංවතුරකදී මා කළ යුත්තේ කුමක්ද?'

function searchResponse(overrides: Partial<SearchResponse> = {}): SearchResponse {
  return {
    query: 'flood',
    top_k: 5,
    total_results: 2,
    results: [
      { text: 'ගංවතුර පාඨය.', filename: 'flood_guide.pdf', page_number: 3, document_id: 'd1', chunk_id: 'c1', score: 0.9 },
      { text: 'නායයෑම් පාඨය. '.repeat(40), filename: '', page_number: null, document_id: 'd2', chunk_id: 'c2', score: 0.8 },
    ],
    message: SEARCH_MESSAGES.success,
    ...overrides,
  }
}

const PDF = new File(['%PDF'], 'guide.pdf', { type: 'application/pdf' })

// --- Pages ------------------------------------------------------------------------------------

describe('every page in every language', () => {
  const PAGES = [
    { path: '/', section: 'home' },
    { path: '/ask', section: 'ask' },
    { path: '/search', section: 'search' },
    { path: '/documents', section: 'documents' },
    { path: '/guide', section: 'guide' },
    { path: '/about', section: 'about' },
    { path: '/no-such-page', section: 'notFound' },
  ] as const

  describe.each(LANGUAGE_CODES)('%s', (language) => {
    const t = DICTIONARIES[language]

    it.each(PAGES)('$path shows its heading, tab title, navigation and footer in the language', async ({ path, section }) => {
      vi.stubEnv('VITE_ENABLE_DOCUMENT_UPLOAD', 'true')
      renderApp(path, language)

      const heading = screen.getByRole('heading', { level: 1 })
      expect(heading).toHaveTextContent(t[section].heading)
      expect(document.title).toBe(t.common.pageTitle(t[section].pageTitle))
      expect(document.documentElement.lang).toBe(language)

      const [nav] = screen.getAllByRole('navigation', { name: t.layout.mainNavigation })
      expect(within(nav).getAllByRole('link').map((link) => link.textContent)).toEqual([
        t.layout.nav.home,
        t.layout.nav.ask,
        t.layout.nav.search,
        t.layout.nav.documents,
        t.layout.nav.guide,
        t.layout.nav.about,
      ])
      expect(screen.getAllByRole('link', { name: t.layout.homeLink })).toHaveLength(2) // sidebar and small screens
      expect(screen.getByRole('group', { name: t.theme.label })).toBeInTheDocument()
      expect(screen.getByRole('link', { name: t.layout.skipToContent })).toBeInTheDocument()
      expect(screen.getByRole('contentinfo')).toHaveTextContent(t.footer.notReplacement)
      expect(await screen.findByText(t.serverStatus.online)).toBeInTheDocument()
    })
  })

  describe.each(TRANSLATED)('%s', (language) => {
    it.each(PAGES)('$path has no English interface text', async ({ path }) => {
      vi.stubEnv('VITE_ENABLE_DOCUMENT_UPLOAD', 'true')
      renderApp(path, language)
      await screen.findByText(DICTIONARIES[language].serverStatus.online)

      expect(englishWords()).toEqual([])
    })

    it.each(['/', '/ask', '/search', '/documents', '/guide', '/about'])('%s shows the machine-translation notice', (path) => {
      vi.stubEnv('VITE_ENABLE_DOCUMENT_UPLOAD', 'true')
      renderApp(path, language)
      expect(screen.getByText(DICTIONARIES[language].translationNotice.interface)).toBeInTheDocument()
    })

    it('the Ask page also says AI answers may come from English documents and are not specialist-reviewed', () => {
      renderApp('/ask', language)
      expect(screen.getByText(DICTIONARIES[language].translationNotice.answers)).toBeInTheDocument()
    })
  })

  it('English pages show no translation notice', () => {
    renderApp('/ask', 'en')
    expect(screen.queryByText(en.translationNotice.interface)).toBeNull()
    expect(screen.queryByText(en.translationNotice.answers)).toBeNull()
  })

  it.each(TRANSLATED)('%s menu toggle names follow the language, and the open menu has no English', async (language) => {
    const user = userEvent.setup()
    const t = DICTIONARIES[language].layout
    renderApp('/', language)

    const toggle = screen.getByRole('button', { name: t.openMenu })
    await user.click(toggle)
    expect(toggle).toHaveAccessibleName(t.closeMenu)
    const menu = document.getElementById('mobile-navigation')!
    expect(within(menu).getByRole('navigation', { name: t.mainNavigation })).toBeInTheDocument()
    expect(englishWords(menu)).toEqual([])
    await user.keyboard('{Escape}')
    expect(screen.getByRole('button', { name: t.openMenu })).toHaveFocus()
  })
})

// --- Answer statuses and citations ------------------------------------------------------------

describe('answers in every language', () => {
  describe.each(LANGUAGE_CODES)('%s', (language) => {
    const t = DICTIONARIES[language]

    it.each(NOT_ANSWERED)('status %s: heading, message and announcement', (status) => {
      renderIn(language, <AnswerPanel state={{ phase: 'success', question: QUESTION, response: notAnswered(status) }} />)

      // English shows the backend's text unchanged; Sinhala and Tamil show its translation.
      const message = t.answer.statusMessages[status]
      expect(screen.getByText(t.answer.statusTitles[status])).toBeInTheDocument()
      expect(screen.getByText(message)).toBeInTheDocument()
      expect(screen.getByText(t.answer.notAnswered)).toBeInTheDocument()
      expect(screen.getByTestId('answer-announcer')).toHaveTextContent(
        t.answer.announce.notAnswered(t.answer.statusTitles[status], message),
      )
      expect(screen.getByText(QUESTION)).toBeInTheDocument() // the user's question is never translated
    })

    it('source origin and the international-guidance notice are in the language', () => {
      const [first, second] = askResponse().sources
      const response = askResponse({ sources: [{ ...first, origin: 'international' }, { ...second, origin: 'sri_lanka' }] })
      renderIn(language, <AnswerPanel state={{ phase: 'success', question: QUESTION, response }} />)

      expect(screen.getByText(t.sources.origin.international)).toBeInTheDocument()
      expect(screen.getByText(t.sources.origin.sri_lanka)).toBeInTheDocument()
      expect(screen.getByText(t.sources.internationalTitle)).toBeInTheDocument()
      expect(screen.getByText(t.sources.internationalBody)).toBeInTheDocument()
    })

    it('status answered: AI heading, disclaimer, sources and announcement; the answer text is unchanged', () => {
      renderIn(language, <AnswerPanel state={{ phase: 'success', question: QUESTION, response: askResponse() }} />)

      expect(screen.getByRole('heading', { name: t.answer.aiHeading })).toBeInTheDocument()
      expect(screen.getByRole('heading', { name: t.sources.headingWithCount(2) })).toBeInTheDocument()
      expect(screen.getByText(t.answer.disclaimer)).toBeInTheDocument()
      expect(screen.getByTestId('answer-announcer')).toHaveTextContent(t.answer.announce.ready)
      // Citation links keep [n] exactly and are named in the language, with the file name untouched.
      const link = screen.getByRole('link', { name: t.sources.sourceNameWithPage(1, 'flood_guide.pdf', 4) })
      expect(link).toHaveTextContent('[1]')
      expect(screen.getByRole('link', { name: t.sources.sourceName(2, 'landslide_guide.pdf') })).toHaveTextContent('[2]')
      expect(screen.getByText(t.sources.page(4))).toBeInTheDocument()
      expect(screen.getAllByText(t.sources.cited)).toHaveLength(2)
      expect(screen.getByText(t.sources.check.valid, { exact: false })).toBeInTheDocument()
      expect(screen.queryByText(t.answer.cautionTitle)).toBeNull()
      // The answer, from the server, is shown exactly as received.
      expect(document.body.textContent).toContain('උස් ස්ථානයකට යන්න [1]. ආරක්ෂිතව සිටින්න [2].')
    })

    it.each([
      ['partially_valid', ['[7]']],
      ['invalid', ['[7]', '[9]']],
      ['missing', []],
      [null, []],
    ] as [CitationStatus | null, string[]][])('citation status %s: caution and check result', (status, invalid) => {
      const response = askResponse({
        citation_status: status,
        invalid_citations: invalid,
        cited_source_ids: status === 'partially_valid' ? [1] : [],
        sources: askResponse().sources.map((source) => ({ ...source, cited: status === 'partially_valid' && source.source_id === 1 })),
      })
      renderIn(language, <AnswerPanel state={{ phase: 'success', question: QUESTION, response }} />)

      const key = (status ?? 'unavailable') as Exclude<CitationStatus, 'valid'> | 'unavailable'
      expect(screen.getByText(t.answer.cautionTitle)).toBeInTheDocument()
      expect(screen.getByText(t.answer.cautions[key])).toBeInTheDocument()
      // The citation-check line: "<label><result>."
      const checkLine = screen.getByText(t.sources.checkLabel.trim()).parentElement!
      expect(checkLine.textContent).toBe(`${t.sources.checkLabel}${t.sources.check[key]}.`)
      expect(screen.getByTestId('answer-announcer')).toHaveTextContent(t.answer.announce.readyWithCaution)
      if (invalid.length > 0) {
        // Unmatched references are listed exactly as written.
        expect(screen.getByText(invalid.join(', '), { exact: false })).toBeInTheDocument()
      }
      expect(screen.getAllByText(t.sources.notCited).length).toBeGreaterThan(0)
    })

    it.each([
      ['idle', { phase: 'idle' }, (m: Messages) => m.answer.idle],
      ['loading', { phase: 'loading', question: QUESTION }, (m: Messages) => m.answer.loadingTitle],
      ['cancelled', { phase: 'cancelled' }, (m: Messages) => m.answer.cancelledBody],
    ] as [string, AskState, (m: Messages) => string][])('%s state', (_name, state, text) => {
      renderIn(language, <AnswerPanel state={state} />)
      expect(screen.getByText(text(t))).toBeInTheDocument()
    })

    it('an empty answer and an unknown status are described in the language', () => {
      const { unmount } = renderIn(
        language,
        <AnswerPanel state={{ phase: 'success', question: QUESTION, response: askResponse({ answer: '   ' }) }} />,
      )
      expect(screen.getByText(t.answer.empty)).toBeInTheDocument()
      unmount()
      renderIn(
        language,
        <AnswerPanel state={{ phase: 'success', question: QUESTION, response: askResponse({ status: 'new_status' as AskStatus, answer: 'Server text.' }) }} />,
      )
      expect(screen.getByText(t.answer.statusTitles.unknown)).toBeInTheDocument()
    })
  })

  it.each(TRANSLATED)('%s answer panels contain no English apart from the server’s own text', (language) => {
    for (const response of [askResponse(), askResponse({ citation_status: 'invalid', invalid_citations: ['[7]'], cited_source_ids: [] }), ...NOT_ANSWERED.map(notAnswered)]) {
      const { container, unmount } = renderIn(language, <AnswerPanel state={{ phase: 'success', question: QUESTION, response }} />)
      expect(englishWords(container), response.status).toEqual([])
      unmount()
    }
  })

  it.each(TRANSLATED)('%s answered results repeat the note that AI answers are not specialist-reviewed', (language) => {
    renderIn(language, <AnswerPanel state={{ phase: 'success', question: QUESTION, response: askResponse() }} />)
    expect(screen.getByText(DICTIONARIES[language].translationNotice.answers)).toBeInTheDocument()
  })

  it('a changed backend status message is shown as sent, never replaced by a translation', () => {
    const response = { ...notAnswered('no_documents'), answer: 'A reworded server message.' }
    renderIn('si', <AnswerPanel state={{ phase: 'success', question: QUESTION, response }} />)
    expect(screen.getByText('A reworded server message.')).toBeInTheDocument()
  })
})

// --- API errors -------------------------------------------------------------------------------

describe('request errors in every language', () => {
  const ERRORS = [
    ['network', toApiError(Object.assign(new Error('x'), { isAxiosError: true }))],
    ['aiUnavailable', toApiError(Object.assign(new Error('x'), { isAxiosError: true, response: { status: 503, data: { detail: 'GEMINI_API_KEY is not set' } } }))],
    ['rateLimited', toApiError(Object.assign(new Error('x'), { isAxiosError: true, response: { status: 429, data: {} } }))],
  ] as [keyof Messages['errors'], ApiError][]

  describe.each(LANGUAGE_CODES)('%s', (language) => {
    const t = DICTIONARIES[language]

    it.each(ERRORS)('Ask: %s', (code, error) => {
      renderIn(language, <AnswerPanel state={{ phase: 'error', question: QUESTION, error }} />)
      const alert = screen.getByRole('alert')
      expect(alert).toHaveTextContent(t.answer.errorTitle)
      expect(alert).toHaveTextContent(t.errors[code])
      expect(alert).toHaveTextContent(t.answer.errorKept)
      expect(alert).not.toHaveTextContent('GEMINI_API_KEY') // server internals never shown
    })

    it.each(ERRORS)('Search: %s', (code, error) => {
      renderIn(language, <SearchResultsPanel state={{ phase: 'error', query: 'q', topK: 5, error }} uploadEnabled={false} />)
      expect(screen.getByRole('alert')).toHaveTextContent(t.errors[code])
      expect(screen.getByRole('alert')).toHaveTextContent(t.searchResults.errorTitle)
    })

    it('Upload: a known backend rejection, a timeout and an interrupted processing step', () => {
      const duplicate = toApiError(
        Object.assign(new Error('x'), { isAxiosError: true, response: { status: 409, data: { detail: 'Duplicate document: this PDF has already been uploaded.' } } }),
        'knowledge-base',
      )
      const { unmount } = renderIn(language, <UploadStatusPanel state={{ phase: 'error', file: PDF, error: duplicate, stage: 'uploading' }} />)
      expect(screen.getByRole('alert')).toHaveTextContent(t.serverMessages.duplicate)
      unmount()

      const timeout = toApiError(Object.assign(new Error('x'), { isAxiosError: true, code: 'ECONNABORTED' }))
      const second = renderIn(language, <UploadStatusPanel state={{ phase: 'error', file: PDF, error: timeout, stage: 'uploading' }} />)
      expect(screen.getByRole('alert')).toHaveTextContent(t.uploadStatus.timeout)
      expect(screen.getByRole('alert')).toHaveTextContent(t.uploadStatus.errorUnconfirmedTitle)
      expect(screen.getByRole('alert')).not.toHaveTextContent(t.uploadStatus.errorTitle)
      second.unmount()

      const dropped = toApiError(Object.assign(new Error('x'), { isAxiosError: true }), 'knowledge-base')
      renderIn(language, <UploadStatusPanel state={{ phase: 'error', file: PDF, error: dropped, stage: 'processing' }} />)
      expect(screen.getByRole('alert')).toHaveTextContent(`${t.errors.network} ${t.uploadStatus.processingInterrupted}`)
      expect(screen.getByRole('alert')).toHaveTextContent(t.uploadStatus.errorUnconfirmedTitle)
      expect(screen.getByRole('alert')).not.toHaveTextContent(t.uploadStatus.errorTitle)
    })
  })
})

// --- Search and upload panels -----------------------------------------------------------------

describe('search and upload panels in every language', () => {
  describe.each(LANGUAGE_CODES)('%s', (language) => {
    const t = DICTIONARIES[language]

    it('results: summary with the query, result names, page and show-more control', async () => {
      const user = userEvent.setup()
      renderIn(language, <SearchResultsPanel state={{ phase: 'success', query: 'ගංවතුර', topK: 5, response: searchResponse() }} uploadEnabled={false} />)

      expect(screen.getByText(t.searchResults.passages(2))).toBeInTheDocument()
      const summary = screen.getByText(t.searchResults.passages(2)).closest('p')!
      expect(summary.textContent).toBe(
        t.searchResults.summaryBeforeCount('ගංවතුර') + t.searchResults.passages(2) + t.searchResults.summaryAfterCount('ගංවතුර'),
      )
      expect(screen.getByRole('heading', { name: t.searchResults.resultName(1, 'flood_guide.pdf') })).toBeInTheDocument()
      expect(screen.getByRole('heading', { name: t.searchResults.resultName(2, t.searchResults.unknownDocument) })).toBeInTheDocument()
      expect(screen.getByText(t.searchResults.page(3))).toBeInTheDocument()
      expect(screen.getByTestId('search-announcer')).toHaveTextContent(t.searchResults.announce.found(2))

      const toggle = screen.getByRole('button', { name: t.searchResults.toggleName(false, 2) })
      await user.click(toggle)
      expect(toggle).toHaveAccessibleName(t.searchResults.toggleName(true, 2))
      expect(toggle).toHaveTextContent(t.searchResults.showLess)
    })

    it.each([
      ['no documents', { message: SEARCH_MESSAGES.noCollection, results: [], total_results: 0 }, (m: Messages) => m.searchResults.noDocumentsTitle],
      ['no matches', { message: SEARCH_MESSAGES.noResults, results: [], total_results: 0 }, (m: Messages) => m.searchResults.noneBody],
    ] as [string, Partial<SearchResponse>, (m: Messages) => string][])('%s', (_name, overrides, text) => {
      renderIn(language, <SearchResultsPanel state={{ phase: 'success', query: 'q', topK: 5, response: searchResponse(overrides) }} uploadEnabled={false} />)
      expect(screen.getByText(text(t))).toBeInTheDocument()
    })

    it.each([
      ['uploading', { phase: 'uploading', file: PDF, progress: 0.4 }, (m: Messages) => m.uploadStatus.percentSent(40)],
      ['processing', { phase: 'processing', file: PDF }, (m: Messages) => m.uploadStatus.processingBody],
      ['cancelled', { phase: 'cancelled', file: PDF, stage: 'uploading' }, (m: Messages) => m.uploadStatus.cancelledBody],
      [
        'success',
        { phase: 'success', file: PDF, response: { message: 'ok', document_id: 'd', filename: 'guide.pdf', file_hash: 'h', total_pages: 1, total_chunks: 8, stored_vectors: 8 } },
        (m: Messages) => m.uploadStatus.successTitle,
      ],
    ] as [string, UploadState, (m: Messages) => string][])('upload %s', (_name, state, text) => {
      renderIn(language, <UploadStatusPanel state={state} />)
      expect(screen.getByText(text(t))).toBeInTheDocument()
    })
  })

  it.each(TRANSLATED)('%s search and upload panels contain no English', (language) => {
    const states: ReactNode[] = [
      <SearchResultsPanel key="s1" state={{ phase: 'success', query: 'ගංවතුර', topK: 5, response: searchResponse() }} uploadEnabled={false} />,
      <SearchResultsPanel key="s2" state={{ phase: 'success', query: 'q', topK: 5, response: searchResponse({ message: SEARCH_MESSAGES.noCollection, results: [] }) }} uploadEnabled />,
      ...(['idle', 'loading', 'cancelled'] as const).map((phase) => (
        <SearchResultsPanel key={phase} state={(phase === 'loading' ? { phase, query: 'q', topK: 5 } : { phase }) as SearchState} uploadEnabled={false} />
      )),
      <UploadStatusPanel key="u1" state={{ phase: 'processing', file: PDF }} />,
      <UploadStatusPanel key="u2" state={{ phase: 'cancelled', file: PDF, stage: 'processing' }} />,
      <UploadStatusPanel
        key="u3"
        state={{ phase: 'success', file: PDF, response: { message: 'ok', document_id: 'd', filename: 'guide.pdf', file_hash: 'h', total_pages: 2, total_chunks: 8, stored_vectors: 8 } }}
      />,
    ]
    for (const ui of states) {
      const { container, unmount } = renderIn(language, ui)
      expect(englishWords(container)).toEqual([])
      unmount()
    }
  })
})

// --- Switching language with a page open -------------------------------------------------------

describe('changing the language while a page is open', () => {
  it('updates the Ask page at once, keeping the question, the error kind and the answer', async () => {
    const user = userEvent.setup()
    vi.mocked(askQuestion).mockResolvedValue(askResponse())
    renderApp('/ask', 'en')
    const select = () => screen.getAllByRole('combobox')[0]

    // An input error shown in English becomes Sinhala when the language changes.
    await user.click(screen.getByRole('button', { name: en.ask.submit }))
    expect(screen.getByRole('alert')).toHaveTextContent(en.ask.emptyError)
    await user.selectOptions(select(), 'si')
    expect(screen.getByRole('alert')).toHaveTextContent(si.ask.emptyError)
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent(si.ask.heading)
    expect(document.title).toBe(si.common.pageTitle(si.ask.pageTitle))
    expect(document.documentElement.lang).toBe('si')

    // Ask, then switch to Tamil: the interface changes, the answer from the server does not.
    const box = screen.getByRole('textbox', { name: si.ask.questionLabel })
    await user.type(box, QUESTION)
    await user.click(screen.getByRole('button', { name: si.ask.submit }))
    expect(await screen.findByRole('heading', { name: si.answer.aiHeading })).toBeInTheDocument()
    await user.selectOptions(select(), 'ta')

    expect(screen.getByRole('heading', { name: ta.answer.aiHeading })).toBeInTheDocument()
    expect(screen.getByRole('textbox', { name: ta.ask.questionLabel })).toHaveValue(QUESTION)
    expect(document.body.textContent).toContain(SI_ANSWER)
    expect(screen.getByTestId('answer-announcer')).toHaveTextContent(ta.answer.announce.ready)
    expect(document.documentElement.lang).toBe('ta')
    // Changing the language does not send the question again; it was sent once, with the language selected then (M4).
    expect(askQuestion).toHaveBeenCalledTimes(1)
    expect(vi.mocked(askQuestion).mock.calls[0][0]).toEqual({ question: QUESTION, language: 'si' })
    // The answer was requested in Sinhala and Tamil is now selected: say so instead of asking again.
    expect(screen.getByText(ta.answerLanguage.requestedIn(ta.answerLanguage.names.si, ta.answerLanguage.names.ta))).toBeInTheDocument()
  })

  it('keeps keyboard focus on the selector after a change', async () => {
    const user = userEvent.setup()
    renderApp('/search', 'en')
    const select = screen.getAllByRole('combobox', { name: en.languageSelector.label })[0]

    select.focus()
    await user.selectOptions(select, 'ta')

    expect(screen.getAllByRole('combobox', { name: ta.languageSelector.label })[0]).toHaveFocus()
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent(ta.search.heading)
  })
})
