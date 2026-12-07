import { render, screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { ApiError } from '../../api/errors'
import type { AskResponse, AskStatus, CitationStatus } from '../../api/types'
import type { AskState } from '../../hooks/useAskQuestion'
import { AnswerPanel } from './AnswerPanel'

const QUESTION = 'What should I do when a flood warning is issued?'

/** Test fixture shaped like a real AskResponse; the text is clearly test data. */
function answered(answer: string, citation_status: CitationStatus = 'valid'): AskResponse {
  return {
    answer,
    status: 'answered',
    sources: [{ source_id: 1, filename: 'test-guide.pdf', page_number: 1, document_id: 'test-doc', cited: true }],
    source_ids: [1],
    model: 'test-model',
    citation_status,
    cited_source_ids: citation_status === 'valid' || citation_status === 'partially_valid' ? [1] : [],
    invalid_citations: citation_status === 'invalid' || citation_status === 'partially_valid' ? ['[9]'] : [],
  }
}

function notAnswered(status: AskStatus, answer: string): AskResponse {
  return {
    answer,
    status,
    sources: [],
    source_ids: [],
    model: null,
    citation_status: null,
    cited_source_ids: [],
    invalid_citations: [],
  }
}

function renderPanel(state: AskState) {
  return render(<AnswerPanel state={state} />)
}

const liveRegion = () => screen.getByTestId('answer-announcer')
const success = (response: AskResponse): AskState => ({ phase: 'success', question: QUESTION, response })

describe('AnswerPanel', () => {
  describe('empty and loading states', () => {
    it('shows the empty state and announces nothing', () => {
      renderPanel({ phase: 'idle' })
      expect(screen.getByText('Your answer and the sources it is based on will appear here.')).toBeInTheDocument()
      expect(liveRegion()).toHaveTextContent(/^$/)
    })

    it('shows the loading state, explains slow first answers and announces it once', () => {
      renderPanel({ phase: 'loading', question: QUESTION })
      expect(screen.getByText('Searching the official documents and preparing an answer…')).toBeInTheDocument()
      expect(screen.getByText(/first question after the server restarts can take longer/)).toBeInTheDocument()
      // The visible block is not a second live region.
      expect(screen.getAllByRole('status')).toHaveLength(1)
      expect(liveRegion()).toHaveTextContent('Searching for an answer. This can take a moment.')
    })
  })

  describe('answered', () => {
    it('shows the question, a clear heading, the answer and the AI disclaimer', () => {
      renderPanel(success(answered('Move to higher ground [1].')))

      const article = screen.getByRole('article', { name: 'AI-generated answer' })
      expect(within(article).getByText(QUESTION)).toBeInTheDocument()
      expect(within(article).getByRole('heading', { level: 3, name: 'AI-generated answer' })).toBeInTheDocument()
      expect(within(article).getByText('Move to higher ground [1].')).toBeInTheDocument()
      expect(within(article).getByText(/It is not an official warning or instruction\./)).toBeInTheDocument()
      expect(screen.queryByRole('alert')).not.toBeInTheDocument()
      expect(liveRegion()).toHaveTextContent('Answer ready. It is shown in the Answer section.')
    })

    it('preserves paragraphs and line breaks', () => {
      const { container } = renderPanel(success(answered('First line [1].\nSecond line [1].\n\nSecond paragraph [1].')))

      const paragraphs = within(screen.getByRole('article')).getAllByText(/line|paragraph/)
      expect(paragraphs.map((p) => p.tagName)).toEqual(['P', 'P'])
      expect(paragraphs[0].textContent).toBe('First line [1].\nSecond line [1].')
      expect(paragraphs[0]).toHaveClass('whitespace-pre-line')
      expect(paragraphs[1]).toHaveTextContent('Second paragraph [1].')
      expect(container.querySelector('br')).toBeNull()
    })

    it('renders numbered steps as an ordered list with the original numbers', () => {
      renderPanel(success(answered('Do this:\n1. Switch off the power [1].\n2. Move to higher ground [1].')))

      const list = screen.getByRole('list')
      expect(list.tagName).toBe('OL')
      const items = within(list).getAllByRole('listitem')
      expect(items.map((item) => item.textContent)).toEqual(['Switch off the power [1].', 'Move to higher ground [1].'])
      expect(items.map((item) => item.getAttribute('value'))).toEqual(['1', '2'])
      expect(screen.getByText('Do this:').tagName).toBe('P')
    })

    it('renders bullet lines as an unordered list', () => {
      renderPanel(success(answered('- Water [1]\n- Torch [1]')))

      const list = screen.getByRole('list')
      expect(list.tagName).toBe('UL')
      expect(within(list).getAllByRole('listitem').map((item) => item.textContent)).toEqual(['Water [1]', 'Torch [1]'])
    })

    it('shows markup in the answer as text, never as HTML', () => {
      const markup = '<img src="x" onerror="alert(1)"> <b>bold</b> <a href="https://example.com">link</a>'
      const { container } = renderPanel(success(answered(markup)))

      expect(screen.getByText(markup)).toBeInTheDocument()
      expect(container.querySelector('img, b, a')).toBeNull()
    })

    it('shows markup inside list items as text too', () => {
      const { container } = renderPanel(
        success(answered('1. <script>alert(1)</script> Leave now [1].\n- <a href="javascript:x">click</a> [1]')),
      )

      const items = screen.getAllByRole('listitem')
      expect(items.map((item) => item.textContent)).toEqual([
        '<script>alert(1)</script> Leave now [1].',
        '<a href="javascript:x">click</a> [1]',
      ])
      expect(container.querySelector('script, a')).toBeNull()
    })

    it('handles an empty answer text without crashing', () => {
      renderPanel(success(answered('   ')))
      expect(screen.getByText('The answer was empty.')).toBeInTheDocument()
    })

    it('shows no caution when every citation is valid', () => {
      renderPanel(success(answered('Move to higher ground [1].', 'valid')))
      expect(screen.queryByText('Check this answer carefully')).not.toBeInTheDocument()
    })

    it.each([
      ['partially_valid', /Some of the source references in this answer do not match/],
      ['invalid', /None of the source references in this answer match/],
      ['missing', /This answer does not reference the document passages it was given/],
    ] as const)('shows a caution for citation status "%s"', (citationStatus, text) => {
      renderPanel(success(answered('Move to higher ground.', citationStatus)))

      expect(screen.getByText('Check this answer carefully')).toBeInTheDocument()
      expect(screen.getByText(text)).toBeInTheDocument()
      expect(liveRegion()).toHaveTextContent('Answer ready, with a caution: check this answer carefully.')
      // The answer itself is still shown.
      expect(screen.getByText('Move to higher ground.')).toBeInTheDocument()
    })
  })

  describe('statuses without an answer', () => {
    it.each([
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
    ] as const)('"%s" is shown as no answer, with the backend message', (status, title, message) => {
      renderPanel(success(notAnswered(status, message)))

      expect(screen.getByText(title)).toBeInTheDocument()
      expect(screen.getByText(message)).toBeInTheDocument()
      expect(screen.getByText('SafeLanka AI did not provide an answer to this question.')).toBeInTheDocument()
      expect(screen.getByText(QUESTION)).toBeInTheDocument()
      // Never presented like an answer.
      expect(screen.queryByRole('heading', { name: 'AI-generated answer' })).not.toBeInTheDocument()
      expect(screen.queryByRole('article')).not.toBeInTheDocument()
      expect(screen.queryByRole('alert')).not.toBeInTheDocument()
      expect(liveRegion()).toHaveTextContent(`No answer given: ${title}. ${message}`)
    })

    it('falls back safely for a status this version does not know', () => {
      renderPanel(success(notAnswered('some_future_status' as AskStatus, 'A message from a newer backend.')))
      expect(screen.getByText('No answer available')).toBeInTheDocument()
      expect(screen.getByText('A message from a newer backend.')).toBeInTheDocument()
    })
  })

  describe('errors and cancellation', () => {
    it('shows an error as an alert and leaves the live region empty', () => {
      renderPanel({
        phase: 'error',
        question: QUESTION,
        error: new ApiError('The server took too long to respond. Please try again.', 'timeout'),
      })

      const alert = screen.getByRole('alert')
      expect(alert).toHaveTextContent('Your question could not be answered')
      expect(alert).toHaveTextContent('The server took too long to respond. Please try again.')
      expect(alert).toHaveTextContent('Your question has been kept, so you can try again.')
      expect(liveRegion()).toHaveTextContent(/^$/)
    })

    it('shows a cancellation calmly, not as an error', () => {
      renderPanel({ phase: 'cancelled' })

      expect(screen.getByText('Request cancelled')).toBeInTheDocument()
      expect(screen.queryByRole('alert')).not.toBeInTheDocument()
      expect(screen.getAllByRole('status')).toHaveLength(1)
      expect(liveRegion()).toHaveTextContent('Request cancelled. Your question is still in the question box.')
    })
  })

  describe('live regions', () => {
    const states: [string, AskState, number][] = [
      ['idle', { phase: 'idle' }, 0],
      ['loading', { phase: 'loading', question: QUESTION }, 0],
      ['answered', success(answered('Move to higher ground [1].')), 0],
      ['answered with a citation caution', success(answered('Move to higher ground.', 'missing')), 0],
      ['no_documents', success(notAnswered('no_documents', 'Empty.')), 0],
      ['no_relevant_evidence', success(notAnswered('no_relevant_evidence', 'None found.')), 0],
      ['evidence_too_large', success(notAnswered('evidence_too_large', 'Too large.')), 0],
      ['insufficient_evidence', success(notAnswered('insufficient_evidence', 'Not enough.')), 0],
      ['cancelled', { phase: 'cancelled' }, 0],
      ['error', { phase: 'error', question: QUESTION, error: new ApiError('Failed.', 'network') }, 1],
    ]

    it.each(states)('%s: the announcer is the only status region; only errors add an alert', (_name, state, alerts) => {
      renderPanel(state)

      const statuses = screen.getAllByRole('status')
      expect(statuses).toEqual([liveRegion()])
      expect(liveRegion()).toHaveAttribute('aria-atomic', 'true')
      expect(liveRegion()).toHaveClass('sr-only')
      expect(screen.queryAllByRole('alert')).toHaveLength(alerts)
      // No live region is nested inside another.
      for (const region of [...statuses, ...screen.queryAllByRole('alert')]) {
        expect(region.parentElement?.closest('[role="status"], [role="alert"], [aria-live]')).toBeNull()
      }
    })
  })

  it('keeps the same live region element across state changes', () => {
    const { rerender } = renderPanel({ phase: 'idle' })
    const region = liveRegion()

    rerender(<AnswerPanel state={{ phase: 'loading', question: QUESTION }} />)
    expect(liveRegion()).toBe(region)
    rerender(<AnswerPanel state={success(answered('Move to higher ground [1].'))} />)
    expect(liveRegion()).toBe(region)
    expect(region).toHaveTextContent('Answer ready.')
  })
})
