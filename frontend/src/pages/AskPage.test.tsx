import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { askQuestion } from '../api/ask'
import { toApiError } from '../api/errors'
import type { AskResponse, AskStatus } from '../api/types'
import { cancelFailure, httpFailure, networkFailure, timeoutFailure } from '../test/axiosErrors'
import { AskPage, EMPTY_QUESTION_MESSAGE, QUESTION_TOO_LONG_MESSAGE } from './AskPage'

// The API boundary: no request ever leaves the test.
vi.mock('../api/ask', () => ({ askQuestion: vi.fn() }))
const askQuestionMock = vi.mocked(askQuestion)

const LOADING_TEXT = 'Searching the official documents and preparing an answer…'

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
    'The knowledge base is empty. Upload official documents before asking questions.',
  ],
  [
    'no_relevant_evidence',
    'No relevant information found',
    'No relevant information was found in the uploaded official documents.',
  ],
  [
    'evidence_too_large',
    'Please narrow your question',
    'Relevant information was found but could not be prepared for answering. Please try a more specific question.',
  ],
  [
    'insufficient_evidence',
    'Not enough information to answer',
    'The uploaded official documents do not contain enough information to answer this question.',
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
      expect(askQuestionMock).toHaveBeenCalledWith(
        { question: 'What should I do when a flood warning is issued?' },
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

    it('rejects a question of 1,001 characters without calling the API', async () => {
      const { user, type, textbox, askButton } = setup()

      await type('a'.repeat(1001))
      expect(screen.getByText('1 characters over the 1000-character limit')).toBeInTheDocument()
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
      expect(askButton()).toBeDisabled()
      expect(askButton()).toHaveTextContent('Asking…')
      expect(textbox).toHaveAttribute('readonly')
      expect(screen.getByRole('button', { name: 'Cancel' })).toBeEnabled()

      pending.resolve(makeResponse())

      expect(await screen.findByText('Test answer from the test fixture [1].')).toBeInTheDocument()
      expect(screen.queryByText(LOADING_TEXT)).not.toBeInTheDocument()
      expect(askButton()).toBeEnabled()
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
      await screen.findByText('Test answer from the test fixture [1].')
      expect(askQuestionMock).toHaveBeenCalledOnce()
    })
  })

  describe('responses', () => {
    it('shows an answered response with the question that was asked', async () => {
      askQuestionMock.mockResolvedValue(makeResponse())
      const { user, type, askButton } = setup()

      await type('How do I prepare for a cyclone?')
      await user.click(askButton())

      expect(await screen.findByText('Test answer from the test fixture [1].')).toBeInTheDocument()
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
        expect(screen.queryByText(/Detailed sources and citations/)).not.toBeInTheDocument()
        expect(screen.queryByRole('alert')).not.toBeInTheDocument()
        expect(askButton()).toBeEnabled()
      },
    )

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

      expect(await screen.findByText('Test answer from the test fixture [1].')).toBeInTheDocument()
      expect(screen.queryByRole('alert')).not.toBeInTheDocument()
      expect(askQuestionMock).toHaveBeenCalledTimes(2)
      expect(askQuestionMock.mock.calls[1][0]).toEqual({ question: 'How do I purify drinking water?' })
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
    })

    it('can ask again after cancelling', async () => {
      mockPendingUntilAborted()
      const { user, type, askButton } = setup()

      await type('What should I do during a landslide?')
      await user.click(askButton())
      await user.click(screen.getByRole('button', { name: 'Cancel' }))

      askQuestionMock.mockResolvedValue(makeResponse())
      await user.click(askButton())

      expect(await screen.findByText('Test answer from the test fixture [1].')).toBeInTheDocument()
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
      await waitFor(() => expect(screen.queryByText('Test answer from the test fixture [1].')).not.toBeInTheDocument())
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
})
