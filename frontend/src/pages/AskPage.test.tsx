import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { askQuestion } from '../api/ask'
import { toApiError } from '../api/errors'
import type { AskResponse, AskStatus } from '../api/types'
import { cancelFailure, httpFailure, networkFailure, timeoutFailure } from '../test/axiosErrors'
import { hasExactText } from '../test/textMatchers'
import { AskPage, EMPTY_QUESTION_MESSAGE, QUESTION_TOO_LONG_MESSAGE } from './AskPage'

// The API boundary: no request ever leaves the test.
vi.mock('../api/ask', () => ({ askQuestion: vi.fn() }))
const askQuestionMock = vi.mocked(askQuestion)

const LOADING_TEXT = 'Searching the knowledge base and preparing an answer…'
// The fixture answer; its "[1]" renders as a link to source 1, so match the full text across elements.
const ANSWER_TEXT = hasExactText('Test answer from the test fixture [1].')

/** Test fixture shaped like a real AskResponse; the text is clearly test data. */
function makeResponse(overrides: Partial<AskResponse> = {}): AskResponse {
  return {
    answer: 'Test answer from the test fixture [1].',
    status: 'answered',
    sources: [{ source_id: 1, filename: 'test-guide.pdf', page_number: 4, document_id: 'test-doc', cited: true }],
    source_ids: [1],
    model: 'test-model',
    citation_status: 'valid',
    cited_source_ids: [1],
    invalid_citations: [],
    ...overrides,
  }
}

/** Not-answered responses exactly as the backend builds them (fixed messages from qa_service.py). */
const NOT_ANSWERED_RESPONSES: [Exclude<AskStatus, 'answered'>, string, string][] = [
  [
    'no_documents',
    'The knowledge base has no documents yet',
    'No documents are available in the knowledge base yet.',
  ],
  [
    'no_relevant_evidence',
    'No relevant information found',
    'No relevant information was found in the available documents.',
  ],
  [
    'evidence_too_large',
    'Please narrow your question',
    'Relevant information was found but could not be prepared for answering. Please try a more specific question.',
  ],
  [
    'insufficient_evidence',
    'Not enough information to answer',
    'The available documents do not contain enough information to answer this question reliably.',
  ],
]

function notAnswered(status: AskStatus, answer: string): AskResponse {
  return makeResponse({
    status,
    answer,
    sources: [],
    source_ids: [],
    model: status === 'insufficient_evidence' ? 'test-model' : null,
    citation_status: null,
    cited_source_ids: [],
  })
}

function deferred<T>() {
  let resolve!: (value: T) => void
  let reject!: (reason: unknown) => void
  const promise = new Promise<T>((res, rej) => {
    resolve = res
    reject = rej
  })
  return { promise, resolve, reject }
}

/** A request that only ends when aborted, rejecting the way the API client does. */
function mockPendingUntilAborted() {
  askQuestionMock.mockImplementation(
    (_request, signal) =>
      new Promise((_resolve, reject) => {
        signal?.addEventListener('abort', () => reject(toApiError(cancelFailure())))
      }),
  )
}

function lastSignal(): AbortSignal {
  const signal = askQuestionMock.mock.lastCall?.[1]
  if (!signal) throw new Error('askQuestion was not called with a signal')
  return signal
}

function setup() {
  const user = userEvent.setup()
  render(<AskPage />)
  const textbox = screen.getByRole('textbox', { name: 'Your question' })
  const askButton = () => screen.getByRole('button', { name: /^Ask/ })
  return {
    user,
    textbox,
    askButton,
    async type(text: string) {
      await user.click(textbox)
      await user.paste(text)
    },
  }
}

beforeEach(() => {
  askQuestionMock.mockReset()
})

describe('AskPage', () => {
  it('starts with an enabled Ask button and an empty answer area', () => {
    const { askButton } = setup()
    expect(askButton()).toBeEnabled()
    expect(askButton()).toHaveAttribute('aria-disabled', 'false')
    expect(screen.getByText('Your answer and the sources it is based on will appear here.')).toBeInTheDocument()
    expect(screen.queryByText(/next update/)).not.toBeInTheDocument()
  })

  describe('validation', () => {
    it('submits a valid question, trimmed, with an abort signal', async () => {
      askQuestionMock.mockResolvedValue(makeResponse())
      const { user, type, askButton } = setup()

      await type('  What should I do when a flood warning is issued?  ')
      await user.click(askButton())

      expect(askQuestionMock).toHaveBeenCalledOnce()
      // M4: the selected interface language (English by default) is sent as the answer language.
      expect(askQuestionMock).toHaveBeenCalledWith(
        { question: 'What should I do when a flood warning is issued?', language: 'en' },
        expect.any(AbortSignal),
      )
    })

    it('rejects an empty question without calling the API', async () => {
      const { user, textbox, askButton } = setup()

      await user.click(askButton())

      expect(screen.getByRole('alert')).toHaveTextContent(EMPTY_QUESTION_MESSAGE)
      expect(textbox).toHaveAttribute('aria-invalid', 'true')
      expect(textbox).toHaveAccessibleDescription(expect.stringContaining(EMPTY_QUESTION_MESSAGE))
      expect(askQuestionMock).not.toHaveBeenCalled()
    })

    it('rejects a whitespace-only question without calling the API', async () => {
      const { user, type, askButton } = setup()

      await type('   \n\t  ')
      await user.click(askButton())

      expect(screen.getByRole('alert')).toHaveTextContent(EMPTY_QUESTION_MESSAGE)
      expect(askQuestionMock).not.toHaveBeenCalled()
    })

    it('clears the validation message when the question is edited', async () => {
      const { user, type, textbox, askButton } = setup()

      await user.click(askButton())
      expect(screen.getByRole('alert')).toBeInTheDocument()

      await type('F')
      expect(screen.queryByRole('alert')).not.toBeInTheDocument()
      expect(textbox).toHaveAttribute('aria-invalid', 'false')
    })

    it('accepts a question of exactly 1,000 characters', async () => {
      askQuestionMock.mockResolvedValue(makeResponse())
      const { user, type, askButton } = setup()

      await type('a'.repeat(1000))
      expect(screen.getByText('1000 / 1000 characters')).toBeInTheDocument()
      await user.click(askButton())

      expect(askQuestionMock).toHaveBeenCalledOnce()
      expect(askQuestionMock.mock.lastCall?.[0].question).toHaveLength(1000)
    })

    it('counts characters over the limit with singular and plural wording', async () => {
      const { type } = setup()

      await type('a'.repeat(1001))
      expect(screen.getByText('1 character over the 1000-character limit')).toBeInTheDocument()
      await type('a')
      expect(screen.getByText('2 characters over the 1000-character limit')).toBeInTheDocument()
      expect(screen.queryByText(/1 characters/)).not.toBeInTheDocument()
    })

    it('rejects a question of 1,001 characters without calling the API', async () => {
      const { user, type, textbox, askButton } = setup()

      await type('a'.repeat(1001))
      expect(screen.getByText('1 character over the 1000-character limit')).toBeInTheDocument()
      await user.click(askButton())

      expect(screen.getByRole('alert')).toHaveTextContent(QUESTION_TOO_LONG_MESSAGE)
      expect(textbox).toHaveAttribute('aria-invalid', 'true')
      expect(askQuestionMock).not.toHaveBeenCalled()
    })
  })

  describe('while a request is running', () => {
    it('shows the loading state, then the answer', async () => {
      const pending = deferred<AskResponse>()
      askQuestionMock.mockReturnValue(pending.promise)
      const { user, type, textbox, askButton } = setup()

      await type('What should I pack in an emergency kit?')
      await user.click(askButton())

      expect(screen.getByText(LOADING_TEXT)).toBeInTheDocument()
      expect(screen.getByText(/first question after the server restarts can take longer/)).toBeInTheDocument()
      // aria-disabled rather than disabled, so keyboard focus is not lost.
      expect(askButton()).toHaveAttribute('aria-disabled', 'true')
      expect(askButton()).toBeEnabled()
      expect(askButton()).toHaveTextContent('Asking…')
      expect(textbox).toHaveAttribute('readonly')
      expect(screen.getByRole('button', { name: 'Cancel' })).toBeEnabled()

      pending.resolve(makeResponse())

      expect(await screen.findByText(ANSWER_TEXT)).toBeInTheDocument()
      expect(screen.queryByText(LOADING_TEXT)).not.toBeInTheDocument()
      expect(askButton()).toBeEnabled()
      expect(askButton()).toHaveAttribute('aria-disabled', 'false')
      expect(askButton()).toHaveTextContent('Ask')
      expect(textbox).not.toHaveAttribute('readonly')
      expect(screen.queryByRole('button', { name: 'Cancel' })).not.toBeInTheDocument()
    })

    it('sends only one request for repeated clicks and submits', async () => {
      const pending = deferred<AskResponse>()
      askQuestionMock.mockReturnValue(pending.promise)
      const { user, type, askButton } = setup()

      await type('Where is the nearest evacuation centre?')
      const form = askButton().closest('form')!
      fireEvent.submit(form)
      fireEvent.submit(form)
      await user.dblClick(askButton())

      expect(askQuestionMock).toHaveBeenCalledOnce()

      pending.resolve(makeResponse())
      await screen.findByText(ANSWER_TEXT)
      expect(askQuestionMock).toHaveBeenCalledOnce()
    })
  })

  describe('responses', () => {
    it('shows an answered response with the question that was asked', async () => {
      askQuestionMock.mockResolvedValue(makeResponse())
      const { user, type, askButton } = setup()

      await type('How do I prepare for a cyclone?')
      await user.click(askButton())

      expect(await screen.findByText(ANSWER_TEXT)).toBeInTheDocument()
      const answerRegion = screen.getByRole('region', { name: 'Answer' })
      expect(within(answerRegion).getByText('How do I prepare for a cyclone?')).toBeInTheDocument()
      expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    })

    it.each(NOT_ANSWERED_RESPONSES)(
      'shows the backend message for status "%s"',
      async (status, title, backendMessage) => {
        askQuestionMock.mockResolvedValue(notAnswered(status, backendMessage))
        const { user, type, askButton } = setup()

        await type('Is there a landslide warning for Badulla?')
        await user.click(askButton())

        expect(await screen.findByText(title)).toBeInTheDocument()
        expect(screen.getByText(backendMessage)).toBeInTheDocument()
        expect(screen.queryByRole('heading', { name: 'AI-generated answer' })).not.toBeInTheDocument()
        expect(screen.queryByRole('alert')).not.toBeInTheDocument()
        expect(askButton()).toBeEnabled()
        expect(askButton()).toHaveAttribute('aria-disabled', 'false')
      },
    )

    it('shows the sources from the response and links verified references to them', async () => {
      askQuestionMock.mockResolvedValue(
        makeResponse({
          answer: 'Switch off the power [1]. Move to higher ground [2]. See also [5].',
          sources: [
            { source_id: 1, filename: 'test-flood-guide.pdf', page_number: 3, document_id: 'test-doc-a', cited: true },
            { source_id: 2, filename: 'test-landslide-guide.pdf', page_number: null, document_id: 'test-doc-b', cited: true },
            { source_id: 4, filename: 'test-cyclone-guide.pdf', page_number: 9, document_id: 'test-doc-c', cited: false },
          ],
          source_ids: [1, 2, 4],
          citation_status: 'partially_valid',
          cited_source_ids: [1, 2],
          invalid_citations: ['[5]'],
        }),
      )
      const { user, type, askButton } = setup()

      await type('What should I do in a flood?')
      await user.click(askButton())

      const sources = await screen.findByRole('region', { name: 'Sources (3)' })
      const cards = within(sources).getAllByRole('listitem')
      expect(cards.map((card) => card.getAttribute('aria-label'))).toEqual([
        'Source 1: test-flood-guide.pdf, page 3, cited in answer',
        'Source 2: test-landslide-guide.pdf, cited in answer',
        'Source 4: test-cyclone-guide.pdf, page 9, not cited',
      ])
      expect(within(sources).getByText('[5]')).toBeInTheDocument()

      const links = screen.getAllByRole('link')
      expect(links.map((link) => link.textContent)).toEqual(['[1]', '[2]'])
      await user.click(links[1])
      expect(cards[1]).toHaveFocus()
      // The question and the Ask button are unaffected.
      expect(screen.getByRole('textbox', { name: 'Your question' })).toHaveValue('What should I do in a flood?')
      expect(askButton()).toHaveAttribute('aria-disabled', 'false')
    })

    it('does not crash on a status this version does not know', async () => {
      askQuestionMock.mockResolvedValue(
        notAnswered('some_future_status' as AskStatus, 'A message from a newer backend.'),
      )
      const { user, type, askButton } = setup()

      await type('Flood?')
      await user.click(askButton())

      expect(await screen.findByText('No answer available')).toBeInTheDocument()
      expect(screen.getByText('A message from a newer backend.')).toBeInTheDocument()
    })
  })

  describe('errors', () => {
    it.each([
      ['HTTP 400', httpFailure(400, { detail: 'Invalid request.' }), 'Invalid request.'],
      ['HTTP 409', httpFailure(409, { detail: 'Conflict with the current state.' }), 'Conflict with the current state.'],
      ['HTTP 413', httpFailure(413, { detail: 'The request is too large.' }), 'The request is too large.'],
      [
        'HTTP 422 (request validation)',
        httpFailure(422, {
          detail: [{ type: 'value_error', loc: ['body', 'question'], msg: 'Value error', input: 'PRIVATE TEXT' }],
        }),
        'Please check your input and try again.',
      ],
      [
        'HTTP 429',
        httpFailure(429, { detail: 'Gemini API rate limit or quota exceeded. Please try again later.' }),
        'Too many requests right now. Please wait a moment and try again.',
      ],
      [
        'HTTP 500',
        httpFailure(500, { detail: 'An unexpected error occurred while answering the question.' }),
        'The server ran into a problem. Please try again.',
      ],
      [
        'HTTP 502',
        httpFailure(502, { detail: 'The Gemini API request failed.' }),
        'The AI service could not complete the request. Please try again.',
      ],
      [
        'HTTP 503',
        httpFailure(503, { detail: 'Gemini AI is not configured on the server: GEMINI_API_KEY is not set.' }),
        'The AI service is temporarily unavailable. Please try again later.',
      ],
      [
        'HTTP 504',
        httpFailure(504, { detail: 'The Gemini API request timed out. Please try again later.' }),
        'The AI service took too long to respond. Please try again.',
      ],
      ['a network failure', networkFailure(), 'Cannot reach the SafeLanka AI server. Check your connection and try again.'],
      ['a timeout', timeoutFailure(), 'The server took too long to respond. Please try again.'],
      ['an unexpected error', new TypeError('internal detail'), 'Something went wrong. Please try again.'],
    ])('shows a safe message for %s and keeps the question', async (_name, failure, message) => {
      askQuestionMock.mockRejectedValue(toApiError(failure))
      const { user, type, textbox, askButton } = setup()

      await type('What are the flood evacuation routes?')
      await user.click(askButton())

      const alert = await screen.findByRole('alert')
      expect(alert).toHaveTextContent('Your question could not be answered')
      expect(alert).toHaveTextContent(message)
      expect(alert).not.toHaveTextContent(/PRIVATE TEXT|internal detail|GEMINI_API_KEY/)
      expect(textbox).toHaveValue('What are the flood evacuation routes?')
      expect(askButton()).toBeEnabled()
      expect(askButton()).toHaveAttribute('aria-disabled', 'false')
    })

    it('can retry the same question after a failure', async () => {
      askQuestionMock
        .mockRejectedValueOnce(toApiError(httpFailure(503, { detail: 'The knowledge base is temporarily unavailable.' })))
        .mockResolvedValueOnce(makeResponse())
      const { user, type, askButton } = setup()

      await type('How do I purify drinking water?')
      await user.click(askButton())
      await screen.findByRole('alert')

      await user.click(askButton())

      expect(await screen.findByText(ANSWER_TEXT)).toBeInTheDocument()
      expect(screen.queryByRole('alert')).not.toBeInTheDocument()
      expect(askQuestionMock).toHaveBeenCalledTimes(2)
      expect(askQuestionMock.mock.calls[1][0]).toEqual({ question: 'How do I purify drinking water?', language: 'en' })
    })
  })

  describe('cancellation', () => {
    it('cancels the running request without showing an error', async () => {
      mockPendingUntilAborted()
      const { user, type, textbox, askButton } = setup()

      await type('What should I do during a landslide?')
      await user.click(askButton())
      const signal = lastSignal()
      expect(signal.aborted).toBe(false)

      await user.click(screen.getByRole('button', { name: 'Cancel' }))

      expect(signal.aborted).toBe(true)
      expect(await screen.findByText('Request cancelled')).toBeInTheDocument()
      expect(screen.queryByRole('alert')).not.toBeInTheDocument()
      expect(screen.queryByText(LOADING_TEXT)).not.toBeInTheDocument()
      expect(textbox).toHaveValue('What should I do during a landslide?')
      expect(askButton()).toBeEnabled()
      expect(askButton()).toHaveAttribute('aria-disabled', 'false')
    })

    it('can ask again after cancelling', async () => {
      mockPendingUntilAborted()
      const { user, type, askButton } = setup()

      await type('What should I do during a landslide?')
      await user.click(askButton())
      await user.click(screen.getByRole('button', { name: 'Cancel' }))

      askQuestionMock.mockResolvedValue(makeResponse())
      await user.click(askButton())

      expect(await screen.findByText(ANSWER_TEXT)).toBeInTheDocument()
      expect(askQuestionMock).toHaveBeenCalledTimes(2)
    })

    it('treats a request cancelled outside the page as cancelled, not as an error', async () => {
      askQuestionMock.mockRejectedValue(toApiError(cancelFailure()))
      const { user, type, askButton } = setup()

      await type('Flood?')
      await user.click(askButton())

      expect(await screen.findByText('Request cancelled')).toBeInTheDocument()
      expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    })

    it('ignores a response that arrives after cancelling', async () => {
      const pending = deferred<AskResponse>()
      askQuestionMock.mockReturnValue(pending.promise)
      const { user, type, askButton } = setup()

      await type('Flood?')
      await user.click(askButton())
      await user.click(screen.getByRole('button', { name: 'Cancel' }))
      pending.resolve(makeResponse())

      expect(await screen.findByText('Request cancelled')).toBeInTheDocument()
      await waitFor(() => expect(screen.queryByText(ANSWER_TEXT)).not.toBeInTheDocument())
    })

    it('aborts the running request when the page is closed', async () => {
      mockPendingUntilAborted()
      const consoleError = vi.spyOn(console, 'error')
      const user = userEvent.setup()
      const { unmount } = render(<AskPage />)

      await user.click(screen.getByRole('textbox', { name: 'Your question' }))
      await user.paste('Flood?')
      await user.click(screen.getByRole('button', { name: /^Ask/ }))
      const signal = lastSignal()

      unmount()

      expect(signal.aborted).toBe(true)
      await Promise.resolve()
      expect(consoleError).not.toHaveBeenCalled()
    })
  })

  describe('focus and announcements', () => {
    const liveRegion = () => screen.getByTestId('answer-announcer')

    it('keeps focus on Ask while the request runs and after the answer arrives', async () => {
      const pending = deferred<AskResponse>()
      askQuestionMock.mockReturnValue(pending.promise)
      const { user, type, askButton } = setup()

      await type('How do I prepare for a flood?')
      await user.click(askButton())
      expect(askButton()).toHaveFocus()

      // Activating the focused, aria-disabled button again sends nothing.
      await user.keyboard('{Enter}')
      expect(askQuestionMock).toHaveBeenCalledOnce()

      pending.resolve(makeResponse())
      await screen.findByText(ANSWER_TEXT)
      expect(askButton()).toHaveFocus()
    })

    it('returns focus to Ask after cancelling with the keyboard', async () => {
      mockPendingUntilAborted()
      const { user, type, askButton } = setup()

      await type('What should I do during a landslide?')
      await user.click(askButton())
      await user.tab({ shift: true })
      expect(screen.getByRole('button', { name: 'Cancel' })).toHaveFocus()

      await user.keyboard('{Enter}')

      expect(await screen.findByText('Request cancelled')).toBeInTheDocument()
      expect(screen.queryByRole('button', { name: 'Cancel' })).not.toBeInTheDocument()
      expect(askButton()).toHaveFocus()
    })

    it('returns focus to Ask when the answer arrives while Cancel has focus', async () => {
      const pending = deferred<AskResponse>()
      askQuestionMock.mockReturnValue(pending.promise)
      const { user, type, askButton } = setup()

      await type('Flood?')
      await user.click(askButton())
      await user.tab({ shift: true })
      expect(screen.getByRole('button', { name: 'Cancel' })).toHaveFocus()

      pending.resolve(makeResponse())

      await screen.findByText(ANSWER_TEXT)
      expect(askButton()).toHaveFocus()
    })

    it('does not move focus out of the question box when the answer arrives', async () => {
      const pending = deferred<AskResponse>()
      askQuestionMock.mockReturnValue(pending.promise)
      const { user, type, textbox, askButton } = setup()

      await type('Flood?')
      await user.click(askButton())
      await user.click(textbox)
      expect(textbox).toHaveFocus()

      pending.resolve(makeResponse())

      await screen.findByText(ANSWER_TEXT)
      expect(textbox).toHaveFocus()
    })

    it('returns focus to Ask after cancelling with the mouse', async () => {
      mockPendingUntilAborted()
      const { user, type, askButton } = setup()

      await type('Flood?')
      await user.click(askButton())
      await user.click(screen.getByRole('button', { name: 'Cancel' }))

      expect(await screen.findByText('Request cancelled')).toBeInTheDocument()
      expect(askButton()).toHaveFocus()
    })

    it('keeps focus on Ask when an error arrives', async () => {
      const pending = deferred<AskResponse>()
      askQuestionMock.mockReturnValue(pending.promise)
      const { user, type, textbox, askButton } = setup()

      await type('Flood?')
      await user.click(askButton())
      pending.reject(toApiError(httpFailure(502, { detail: 'The Gemini API request failed.' })))

      expect(await screen.findByRole('alert')).toHaveTextContent('The AI service could not complete the request.')
      expect(askButton()).toHaveFocus()
      expect(textbox).toHaveValue('Flood?')
    })

    it('returns focus to Ask when an error arrives while Cancel has focus', async () => {
      const pending = deferred<AskResponse>()
      askQuestionMock.mockReturnValue(pending.promise)
      const { user, type, askButton } = setup()

      await type('Flood?')
      await user.click(askButton())
      await user.tab({ shift: true })
      expect(screen.getByRole('button', { name: 'Cancel' })).toHaveFocus()

      pending.reject(toApiError(timeoutFailure()))

      expect(await screen.findByRole('alert')).toHaveTextContent('The server took too long to respond.')
      expect(askButton()).toHaveFocus()
    })

    it('has exactly one status live region on the page, the answer announcer', async () => {
      askQuestionMock.mockResolvedValue(makeResponse({ citation_status: 'missing', cited_source_ids: [] }))
      const { user, type, askButton } = setup()
      expect(screen.getAllByRole('status')).toEqual([liveRegion()])
      // The static emergency notice is not a live region.
      expect(screen.getByText('In an emergency').closest('[role], [aria-live]')).toBeNull()

      await type('Flood?')
      await user.click(askButton())
      await screen.findByText('Check this answer carefully')

      expect(screen.getAllByRole('status')).toEqual([liveRegion()])
      expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    })

    it('announces the loading state and the answer in one persistent live region', async () => {
      const pending = deferred<AskResponse>()
      askQuestionMock.mockReturnValue(pending.promise)
      const { user, type, askButton } = setup()
      const region = liveRegion()
      expect(region).toHaveTextContent(/^$/)

      await type('Flood?')
      await user.click(askButton())
      expect(liveRegion()).toBe(region)
      expect(region).toHaveTextContent('Searching for an answer. This can take a moment.')

      pending.resolve(makeResponse())

      await waitFor(() => expect(region).toHaveTextContent('Answer ready. It is shown in the Answer section.'))
      expect(liveRegion()).toBe(region)
    })

    it('announces a status without an answer', async () => {
      askQuestionMock.mockResolvedValue(
        notAnswered('no_relevant_evidence', 'No relevant information was found in the available documents.'),
      )
      const { user, type, askButton } = setup()

      await type('Flood?')
      await user.click(askButton())

      await waitFor(() =>
        expect(liveRegion()).toHaveTextContent(
          'No answer given: No relevant information found. No relevant information was found in the available documents.',
        ),
      )
    })

    it('announces a cancellation politely and an error as an alert', async () => {
      mockPendingUntilAborted()
      const { user, type, askButton } = setup()

      await type('Flood?')
      await user.click(askButton())
      await user.click(screen.getByRole('button', { name: 'Cancel' }))
      expect(liveRegion()).toHaveTextContent('Request cancelled. Your question is still in the question box.')
      expect(screen.queryByRole('alert')).not.toBeInTheDocument()

      askQuestionMock.mockRejectedValue(toApiError(networkFailure()))
      await user.click(askButton())

      expect(await screen.findByRole('alert')).toHaveTextContent('Cannot reach the SafeLanka AI server.')
      expect(liveRegion()).toHaveTextContent(/^$/)
    })
  })
})
