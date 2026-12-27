import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import App from '../App'
import { askQuestion } from '../api/ask'
import { toApiError } from '../api/errors'
import { getHealth } from '../api/health'
import { searchKnowledgeBase } from '../api/search'
import { QUESTION_MAX_LENGTH, type AnswerLanguage, type AskResponse, type AskStatus } from '../api/types'
import { LANGUAGE_STORAGE_KEY, type Language } from '../i18n/languages'
import type { Messages } from '../i18n/messages'
import { en } from '../i18n/messages/en'
import { si } from '../i18n/messages/si'
import { ta } from '../i18n/messages/ta'

// M4: the selected language is sent with each question, and the answer's language metadata is shown.
vi.mock('../api/ask', () => ({ askQuestion: vi.fn() }))
vi.mock('../api/health', () => ({ getHealth: vi.fn() }))
vi.mock('../api/search', () => ({ searchKnowledgeBase: vi.fn() }))
vi.mock('../api/documents', () => ({ uploadDocument: vi.fn() }))

const DICTIONARIES: Record<Language, Messages> = { en, si, ta }
const QUESTIONS: Record<Language, string> = {
  en: 'What should I do when a flood warning is issued?',
  si: 'ගංවතුර අනතුරු ඇඟවීමක් ලැබුණු විට මා කළ යුත්තේ කුමක්ද?',
  ta: 'வெள்ள எச்சரிக்கை விடுக்கப்பட்டால் நான் என்ன செய்ய வேண்டும்?',
}
const ANSWERS: Record<Language, string> = {
  en: 'Move to higher ground [1].',
  si: 'උස් ස්ථානයකට යන්න [1].',
  ta: 'உயரமான இடத்துக்குச் செல்லுங்கள் [1].',
}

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

function response(overrides: Partial<AskResponse> = {}): AskResponse {
  return {
    answer: ANSWERS.en,
    status: 'answered',
    sources: [{ source_id: 1, filename: 'flood_guide.pdf', page_number: 4, document_id: 'd1', cited: true }],
    source_ids: [1],
    model: 'test-model',
    citation_status: 'valid',
    cited_source_ids: [1],
    invalid_citations: [],
    answer_language: 'en',
    query_translated: false,
    ...overrides,
  }
}

/** A fixed backend status message, as M1 sends it: English text, answer_language "en". */
function fixed(status: Exclude<AskStatus, 'answered'>, queryTranslated: boolean): AskResponse {
  return response({
    status,
    answer: en.answer.statusMessages[status],
    sources: [],
    source_ids: [],
    citation_status: null,
    cited_source_ids: [],
    answer_language: 'en',
    query_translated: queryTranslated,
  })
}

function setup(language: Language = 'en') {
  window.localStorage.setItem(LANGUAGE_STORAGE_KEY, language)
  // Every key is still typed; only the timer pause after each key is off, which made long questions time out on a busy computer.
  const user = userEvent.setup({ delay: null })
  render(
    <MemoryRouter initialEntries={['/ask']}>
      <App />
    </MemoryRouter>,
  )
  const t = () => DICTIONARIES[document.documentElement.lang as Language]
  const box = () => screen.getByRole('textbox', { name: t().ask.questionLabel })
  const selector = () => screen.getAllByRole('combobox', { name: t().languageSelector.label })[0]
  async function ask(question: string) {
    await user.clear(box())
    await user.type(box(), question)
    await user.click(screen.getByRole('button', { name: t().ask.submit }))
  }
  return { user, t, box, selector, ask }
}

const sentRequests = () => vi.mocked(askQuestion).mock.calls.map(([request]) => request)

// --- Request payload --------------------------------------------------------------------------

describe('the selected language is sent with the question', () => {
  it.each(['en', 'si', 'ta'] as const)('%s selected: sends language "%s" and the question unchanged', async (language) => {
    vi.mocked(askQuestion).mockResolvedValue(response({ answer: ANSWERS[language], answer_language: language }))
    const { ask } = setup(language)

    await ask(`  ${QUESTIONS[language]}  `)

    expect(askQuestion).toHaveBeenCalledOnce()
    expect(askQuestion).toHaveBeenCalledWith({ question: QUESTIONS[language], language }, expect.any(AbortSignal))
  })

  it('uses the latest selection when the language changes before submitting', async () => {
    vi.mocked(askQuestion).mockResolvedValue(response({ answer: ANSWERS.ta, answer_language: 'ta' }))
    const { user, selector, box, t } = setup('en')

    await user.type(box(), QUESTIONS.ta)
    await user.selectOptions(selector(), 'si')
    await user.selectOptions(selector(), 'ta')
    expect(box()).toHaveValue(QUESTIONS.ta) // the typed question survives the switch
    await user.click(screen.getByRole('button', { name: t().ask.submit }))

    expect(sentRequests()).toEqual([{ question: QUESTIONS.ta, language: 'ta' }])
  })

  it('switching language during or after a request never sends another', async () => {
    let resolve!: (value: AskResponse) => void
    vi.mocked(askQuestion).mockReturnValue(new Promise((done) => (resolve = done)))
    const { user, selector, ask } = setup('si')

    await ask(QUESTIONS.si)
    await user.selectOptions(selector(), 'ta') // while loading
    resolve(response({ answer: ANSWERS.si, answer_language: 'si', query_translated: true }))
    expect(await screen.findByText(ANSWERS.si.replace(' [1].', ''), { exact: false })).toBeInTheDocument()
    await user.selectOptions(selector(), 'en') // after the answer
    await user.selectOptions(selector(), 'si')

    expect(askQuestion).toHaveBeenCalledOnce()
    expect(sentRequests()).toEqual([{ question: QUESTIONS.si, language: 'si' }])
  })

  it('does not send the language to the search endpoint', async () => {
    vi.mocked(searchKnowledgeBase).mockResolvedValue({ query: 'q', top_k: 5, total_results: 0, results: [], message: 'No matching results found.' })
    window.localStorage.setItem(LANGUAGE_STORAGE_KEY, 'si')
    const user = userEvent.setup()
    render(
      <MemoryRouter initialEntries={['/search']}>
        <App />
      </MemoryRouter>,
    )
    await user.type(screen.getByRole('searchbox'), 'ගංවතුර')
    await user.click(screen.getByRole('button', { name: si.search.submit }))

    expect(searchKnowledgeBase).toHaveBeenCalledOnce()
    expect(vi.mocked(searchKnowledgeBase).mock.calls[0][0]).not.toHaveProperty('language')
  })

  it.each(['si', 'ta'] as const)('%s: empty and too-long questions are refused in the language, with no request', async (language) => {
    vi.mocked(askQuestion).mockResolvedValue(response({ answer: ANSWERS[language], answer_language: language }))
    const { user, box, ask, t } = setup(language)

    await user.click(screen.getByRole('button', { name: t().ask.submit }))
    expect(screen.getByRole('alert')).toHaveTextContent(t().ask.emptyError)

    await user.click(box())
    await user.paste('අ'.repeat(QUESTION_MAX_LENGTH + 1))
    await user.click(screen.getByRole('button', { name: t().ask.submit }))
    expect(screen.getByRole('alert')).toHaveTextContent(t().ask.tooLongError(QUESTION_MAX_LENGTH))

    await ask('අ'.repeat(5))
    expect(askQuestion).toHaveBeenCalledOnce() // only the valid one
  })

  it.each(['si', 'ta'] as const)('%s: cancelling aborts the request and keeps the question', async (language) => {
    vi.mocked(askQuestion).mockImplementation((_request, signal) => new Promise((_resolve, reject) => {
      signal?.addEventListener('abort', () => reject(Object.assign(new Error('canceled'), { name: 'CanceledError' })))
    }))
    const { user, box, ask, t } = setup(language)

    await ask(QUESTIONS[language])
    await user.click(screen.getByRole('button', { name: t().common.cancel }))

    expect(vi.mocked(askQuestion).mock.calls[0][1]?.aborted).toBe(true)
    expect(screen.getByText(t().answer.cancelledBody)).toBeInTheDocument()
    expect(box()).toHaveValue(QUESTIONS[language])
  })
})

// --- Response handling ------------------------------------------------------------------------

describe('answer language and translation metadata', () => {
  it.each(['en', 'si', 'ta'] as const)('%s answer with %s selected: no language notices, answer marked with its language', async (language) => {
    vi.mocked(askQuestion).mockResolvedValue(response({ answer: ANSWERS[language], answer_language: language, query_translated: language !== 'en' }))
    const { ask, t } = setup(language)

    await ask(QUESTIONS[language])

    await screen.findByRole('heading', { name: t().answer.aiHeading })
    const answer = screen.getByTestId('answer-text')
    expect(answer).toHaveAttribute('lang', language)
    expect(answer.textContent).toContain(ANSWERS[language].replace('[1].', ''))
    const link = within(answer).getByRole('link', { name: t().sources.sourceNameWithPage(1, 'flood_guide.pdf', 4) })
    expect(link).toHaveTextContent('[1]')
    // The link's name is interface text: it carries the interface language, not the answer's.
    expect(link.closest('[lang]')).toHaveAttribute('lang', language)
    expect(screen.queryByText(t().answerLanguage.englishAnswerTitle)).toBeNull()
    expect(screen.queryByText(t().answerLanguage.searchedWithOriginalTitle)).toBeNull()
  })

  it.each(['si', 'ta'] as const)('English answer while %s is selected: says so in the interface language', async (language) => {
    vi.mocked(askQuestion).mockResolvedValue(response({ answer_language: language, query_translated: true }))
    const { ask, t } = setup(language)

    await ask(QUESTIONS[language])

    expect(await screen.findByText(t().answerLanguage.englishAnswerTitle)).toBeInTheDocument()
    expect(screen.getByText(t().answerLanguage.englishAnswerBody(t().answerLanguage.names[language]))).toBeInTheDocument()
    // The answer itself is unchanged and marked as English; the citation link keeps the interface language.
    const answer = screen.getByTestId('answer-text')
    expect(answer).toHaveAttribute('lang', 'en')
    expect(answer).toHaveTextContent('Move to higher ground [1].')
    expect(within(answer).getByRole('link').closest('[lang]')).toHaveAttribute('lang', language)
    expect(screen.getByRole('heading', { name: t().answer.aiHeading }).closest('[lang]')).toHaveAttribute('lang', language)
  })

  it('query_translated true: no search notice', async () => {
    vi.mocked(askQuestion).mockResolvedValue(response({ answer: ANSWERS.si, answer_language: 'si', query_translated: true }))
    const { ask } = setup('si')
    await ask(QUESTIONS.si)
    await screen.findByRole('heading', { name: si.answer.aiHeading })
    expect(screen.queryByText(si.answerLanguage.searchedWithOriginalTitle)).toBeNull()
  })

  it.each(['si', 'ta'] as const)('query_translated false for a %s question: the answer is shown with the search notice, not an error', async (language) => {
    // The backend's translation call failed (e.g. a Gemini 429) and it fell back to the original question.
    vi.mocked(askQuestion).mockResolvedValue(response({ answer: ANSWERS[language], answer_language: language, query_translated: false }))
    const { ask, t } = setup(language)

    await ask(QUESTIONS[language])

    expect(await screen.findByText(t().answerLanguage.searchedWithOriginalTitle)).toBeInTheDocument()
    expect(screen.getByText(t().answerLanguage.searchedWithOriginalBody)).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: t().answer.aiHeading })).toBeInTheDocument()
    expect(screen.queryByRole('alert')).toBeNull()
    expect(screen.queryByText(t().answer.errorTitle)).toBeNull()
  })

  it('query_translated false for an English question with Sinhala selected: no search notice (nothing needed translating)', async () => {
    vi.mocked(askQuestion).mockResolvedValue(response({ answer: ANSWERS.si, answer_language: 'si', query_translated: false }))
    const { ask } = setup('si')
    await ask(QUESTIONS.en)
    await screen.findByRole('heading', { name: si.answer.aiHeading })
    expect(screen.queryByText(si.answerLanguage.searchedWithOriginalTitle)).toBeNull()
  })

  it.each([
    ['missing', {}],
    ['null', { answer_language: null, query_translated: undefined }],
    ['malformed', { answer_language: 'xx', query_translated: 'no' }],
  ])('%s metadata is handled safely', async (_name, metadata) => {
    const data = response({ answer: ANSWERS.si }) as unknown as Record<string, unknown>
    delete data.answer_language
    delete data.query_translated
    vi.mocked(askQuestion).mockResolvedValue({ ...data, ...metadata } as unknown as AskResponse)
    const { ask } = setup('si')

    await ask(QUESTIONS.si)

    await screen.findByRole('heading', { name: si.answer.aiHeading })
    expect(screen.getByTestId('answer-text')).toHaveAttribute('lang', 'si') // from the text itself
    expect(screen.queryByText(si.answerLanguage.searchedWithOriginalTitle)).toBeNull()
    expect(screen.queryByText(si.answerLanguage.englishAnswerTitle)).toBeNull()
  })

  it('does not trust answer_language over the text: an English text reported as Sinhala still gets the notice', async () => {
    vi.mocked(askQuestion).mockResolvedValue(response({ answer_language: 'si', query_translated: true }))
    const { ask } = setup('si')
    await ask(QUESTIONS.si)
    expect(await screen.findByText(si.answerLanguage.englishAnswerTitle)).toBeInTheDocument()
  })
})

// --- NOT_FOUND, statuses and citations -------------------------------------------------------

describe('insufficient evidence, NOT_FOUND and citations', () => {
  it.each(['en', 'si', 'ta'] as const)('the backend NOT_FOUND result shows the insufficient-evidence UI in %s', async (language) => {
    // M1 turns Gemini's NOT_FOUND into this fixed result, with answer_language "en".
    vi.mocked(askQuestion).mockResolvedValue(fixed('insufficient_evidence', language !== 'en'))
    const { ask, t } = setup(language)

    await ask(QUESTIONS[language])

    expect(await screen.findByText(t().answer.statusTitles.insufficient_evidence)).toBeInTheDocument()
    expect(screen.getByText(t().answer.statusMessages.insufficient_evidence)).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: t().answer.aiHeading })).toBeNull()
    // The fixed message is translated, so no "this answer is in English" notice.
    expect(screen.queryByText(t().answerLanguage.englishAnswerTitle)).toBeNull()
    expect(document.body.textContent).not.toContain('NOT_FOUND')
  })

  it.each(['NOT_FOUND', '**NOT_FOUND**.', ' `NOT_FOUND` '])('a bare sentinel (%j) arriving as an answer is never shown as one', async (sentinel) => {
    vi.mocked(askQuestion).mockResolvedValue(response({ answer: sentinel, answer_language: 'si', citation_status: 'missing', cited_source_ids: [], query_translated: true }))
    const { ask } = setup('si')

    await ask(QUESTIONS.si)

    expect(await screen.findByText(si.answer.statusTitles.insufficient_evidence)).toBeInTheDocument()
    expect(screen.getByText(si.answer.statusMessages.insufficient_evidence)).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: si.answer.aiHeading })).toBeNull()
    expect(screen.queryByRole('link', { name: /flood_guide/ })).toBeNull()
    expect(document.body.textContent).not.toContain('NOT_FOUND')
    expect(screen.getByTestId('answer-announcer')).toHaveTextContent(si.answer.statusTitles.insufficient_evidence)
  })

  it('a translated "not found" reply stays an unverified answer: caution shown, nothing linked', async () => {
    // e.g. Gemini translated the sentinel; the backend cannot match it, and no source is cited.
    vi.mocked(askQuestion).mockResolvedValue(response({
      answer: 'හමු නොවීය',
      answer_language: 'si',
      query_translated: true,
      citation_status: 'missing',
      cited_source_ids: [],
      sources: [{ source_id: 1, filename: 'flood_guide.pdf', page_number: 4, document_id: 'd1', cited: false }],
    }))
    const { ask } = setup('si')

    await ask(QUESTIONS.si)

    expect(await screen.findByText(si.answer.cautionTitle)).toBeInTheDocument()
    expect(screen.getByText(si.answer.cautions.missing)).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /flood_guide/ })).toBeNull()
    expect(screen.getByText(si.sources.notCited)).toBeInTheDocument()
  })

  it.each([
    ['partially_valid', ['[7]'], [1]],
    ['invalid', ['[7]'], []],
  ] as const)('citation status %s in Tamil keeps the [n] text and the caution', async (status, invalid, cited) => {
    vi.mocked(askQuestion).mockResolvedValue(response({
      answer: 'உயரமான இடம் [1] [7].',
      answer_language: 'ta',
      query_translated: true,
      citation_status: status,
      invalid_citations: [...invalid],
      cited_source_ids: [...cited],
      sources: [{ source_id: 1, filename: 'flood_guide.pdf', page_number: 4, document_id: 'd1', cited: cited.length > 0 }],
    }))
    const { ask } = setup('ta')

    await ask(QUESTIONS.ta)

    expect(await screen.findByText(ta.answer.cautions[status])).toBeInTheDocument()
    const answer = screen.getByTestId('answer-text')
    expect(answer).toHaveTextContent('உயரமான இடம் [1] [7].')
    expect(within(answer).queryByRole('link', { name: /\[7\]/ })).toBeNull()
    expect(within(answer).queryAllByRole('link')).toHaveLength(cited.length)
  })

  it.each([
    ['no_documents', false, false],
    ['no_documents', true, false],
    ['no_relevant_evidence', true, false],
    ['no_relevant_evidence', false, true],
    ['evidence_too_large', true, false],
    ['evidence_too_large', false, true],
    ['insufficient_evidence', true, false],
    ['insufficient_evidence', false, true],
  ] as const)('%s (query_translated %s) in Sinhala: the translated fixed message; search notice %s', async (status, translated, notice) => {
    vi.mocked(askQuestion).mockResolvedValue(fixed(status, translated))
    const { ask } = setup('si')

    await ask(QUESTIONS.si)

    expect(await screen.findByText(si.answer.statusMessages[status])).toBeInTheDocument()
    expect(screen.getByText(si.answer.statusTitles[status])).toBeInTheDocument()
    // The search notice follows query_translated, except with no documents, where it would only confuse.
    expect(screen.queryByText(si.answerLanguage.searchedWithOriginalTitle) !== null).toBe(notice)
  })
})

// --- Errors -----------------------------------------------------------------------------------

describe('errors in the selected language', () => {
  const httpError = (status: number, detail: string) =>
    toApiError(Object.assign(new Error('x'), { isAxiosError: true, response: { status, data: { detail } } }), 'ai')

  it.each([
    ['si', 429, 'Gemini API rate limit or quota exceeded. Please try again later.', 'rateLimited'],
    ['ta', 429, 'Gemini API rate limit or quota exceeded. Please try again later.', 'rateLimited'],
    ['si', 503, 'Gemini AI is not configured on the server: GEMINI_API_KEY is not set.', 'aiUnavailable'],
    ['ta', 504, 'The Gemini API request timed out. Please try again later.', 'aiTimeout'],
    ['en', 429, 'Gemini API rate limit or quota exceeded. Please try again later.', 'rateLimited'],
  ] as [AnswerLanguage, number, string, keyof Messages['errors']][])(
    '%s: an answer-generation failure (HTTP %s) shows the fixed error, never the server text',
    async (language, status, detail, code) => {
      vi.mocked(askQuestion).mockRejectedValue(httpError(status, detail))
      const { ask, t, box } = setup(language)

      await ask(QUESTIONS[language])

      const alert = await screen.findByRole('alert')
      expect(alert).toHaveTextContent(t().answer.errorTitle)
      expect(alert).toHaveTextContent(t().errors[code])
      expect(alert).not.toHaveTextContent('Gemini')
      expect(alert).not.toHaveTextContent('GEMINI_API_KEY')
      expect(screen.queryByText(t().answerLanguage.searchedWithOriginalTitle)).toBeNull()
      expect(box()).toHaveValue(QUESTIONS[language])
    },
  )
})
