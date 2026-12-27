import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import { ApiError } from '../../api/errors'
import type { AskResponse, AskStatus, CitationStatus } from '../../api/types'
import type { AskState } from '../../hooks/useAskQuestion'
import { en } from '../../i18n/messages/en'
import { hasExactText } from '../../test/textMatchers'
import { AnswerPanel } from './AnswerPanel'
import { SourceList } from './SourceList'

const QUESTION = 'What should I do when a flood warning is issued?'

/** Test fixture shaped like a real AskResponse; the text is clearly test data. */
function answered(answer: string, citation_status: CitationStatus = 'valid'): AskResponse {
  // As the backend builds it: cited === (source_id in cited_source_ids).
  const cited = citation_status === 'valid' || citation_status === 'partially_valid'
  return {
    answer,
    status: 'answered',
    sources: [{ source_id: 1, filename: 'test-guide.pdf', page_number: 1, document_id: 'test-doc', cited }],
    source_ids: [1],
    model: 'test-model',
    citation_status,
    cited_source_ids: cited ? [1] : [],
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
/** Lists in the answer text itself, not the source cards. */
const answerLists = () => {
  const sources = screen.getByRole('region', { name: /^Sources/ })
  return screen.getAllByRole('list').filter((list) => !sources.contains(list))
}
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
      expect(screen.getByText('Searching the knowledge base and preparing an answer…')).toBeInTheDocument()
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
      expect(within(article).getByText(hasExactText('Move to higher ground [1].'))).toBeInTheDocument()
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

      const [list, ...others] = answerLists()
      expect(others).toHaveLength(0)
      expect(list.tagName).toBe('OL')
      const items = within(list).getAllByRole('listitem')
      expect(items.map((item) => item.textContent)).toEqual(['Switch off the power [1].', 'Move to higher ground [1].'])
      expect(items.map((item) => item.getAttribute('value'))).toEqual(['1', '2'])
      expect(screen.getByText('Do this:').tagName).toBe('P')
    })

    it('renders bullet lines as an unordered list', () => {
      renderPanel(success(answered('- Water [1]\n- Torch [1]')))

      const [list, ...others] = answerLists()
      expect(others).toHaveLength(0)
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

      const items = answerLists().flatMap((list) => within(list).getAllByRole('listitem'))
      expect(items.map((item) => item.textContent)).toEqual([
        '<script>alert(1)</script> Leave now [1].',
        '<a href="javascript:x">click</a> [1]',
      ])
      expect(container.querySelector('script, a[href^="javascript"]')).toBeNull()
      // The only links are the verified [1] citations, pointing at the page's own source card.
      const links = screen.getAllByRole('link')
      expect(links).toHaveLength(2)
      for (const link of links) expect(link.getAttribute('href')).toMatch(/^#answer-[A-Za-z0-9_-]+-source-1$/)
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

  describe('sources and citations', () => {
    type SourceRecord = AskResponse['sources'][number]
    const src = (source_id: number, cited: boolean, overrides: Partial<SourceRecord> = {}): SourceRecord => ({
      source_id,
      filename: `test-guide-${source_id}.pdf`,
      page_number: source_id * 2,
      document_id: `test-doc-${source_id}`,
      cited,
      ...overrides,
    })

    /** An answered response built the way the backend builds it. */
    function withSources(
      answer: string,
      sources: SourceRecord[],
      extra: Partial<AskResponse> = {},
    ): AskResponse {
      const cited = sources.filter((s) => s.cited).map((s) => s.source_id)
      return {
        answer,
        status: 'answered',
        sources,
        source_ids: sources.map((s) => s.source_id),
        model: 'test-model',
        citation_status: cited.length ? 'valid' : 'missing',
        cited_source_ids: cited,
        invalid_citations: [],
        ...extra,
      }
    }

    const sourcesRegion = () => screen.getByRole('region', { name: /^Sources/ })
    const cards = () => within(sourcesRegion()).getAllByRole('listitem')
    const card = (n: number) => cards().find((c) => within(c).queryByText(`[${n}]`))!

    it('shows a card with the real filename, page, number and cited state', () => {
      renderPanel(success(withSources('Move to higher ground [1].', [src(1, true, { filename: 'flood-test.pdf', page_number: 4 })])))

      expect(screen.getByRole('heading', { level: 3, name: 'Sources (1)' })).toBeInTheDocument()
      const only = card(1)
      expect(cards()).toEqual([only])
      expect(only).toHaveAccessibleName('Source 1: flood-test.pdf, page 4, cited in answer')
      expect(within(only).getByText('flood-test.pdf')).toBeInTheDocument()
      expect(within(only).getByText('Page 4')).toBeInTheDocument()
      expect(within(only).getByText('Cited in answer')).toBeInTheDocument()
      // Nothing the backend does not return.
      expect(only).not.toHaveTextContent(/test-doc|score|%|official|https?:/i)
    })

    it('shows several sources in order, with gaps, and marks uncited ones', () => {
      renderPanel(
        success(withSources('A [1]. B [4].', [src(1, true), src(3, false), src(4, true)])),
      )

      expect(screen.getByRole('heading', { name: 'Sources (3)' })).toBeInTheDocument()
      expect(cards().map((c) => within(c).getByText(/^\[\d+\]$/).textContent)).toEqual(['[1]', '[3]', '[4]'])
      expect(within(card(3)).getByText('Not cited')).toBeInTheDocument()
      expect(card(3)).toHaveAccessibleName('Source 3: test-guide-3.pdf, page 6, not cited')
      expect(within(card(4)).getByText('Cited in answer')).toBeInTheDocument()
    })

    it('labels who published each document, and only when the backend says so', () => {
      renderPanel(
        success(
          withSources('A [1]. B [2].', [
            src(1, true, { origin: 'sri_lanka' }),
            src(2, true, { origin: 'international' }),
            src(3, false, { origin: null }),
            src(4, false),
            src(5, false, { origin: 'official' as never }),
          ]),
        ),
      )

      expect(within(card(1)).getByText(en.sources.origin.sri_lanka)).toBeInTheDocument()
      expect(within(card(2)).getByText(en.sources.origin.international)).toBeInTheDocument()
      for (const n of [3, 4, 5]) expect(card(n)).not.toHaveTextContent(/Sri Lanka|International|official/i)
    })

    it.each([
      ['cites an international source', [src(1, true, { origin: 'international' })], true],
      ['cites nothing, and an international source was sent', [src(1, false, { origin: 'international' })], true],
      ['cites only a Sri Lankan source', [src(1, true, { origin: 'sri_lanka' }), src(2, false, { origin: 'international' })], false],
      ['has sources of unknown origin', [src(1, true)], false],
    ] as [string, SourceRecord[], boolean][])('international-guidance notice when the answer %s: %#', (_name, sources, shown) => {
      renderPanel(success(withSources('Move to higher ground.', sources)))
      expect(screen.queryAllByText(en.sources.internationalBody)).toHaveLength(shown ? 1 : 0)
    })

    it('omits the page when the backend has none, without a placeholder', () => {
      renderPanel(success(withSources('A [1].', [src(1, true, { page_number: null })])))
      expect(card(1)).not.toHaveTextContent(/page/i)
    })

    it('shows filenames as text, never as HTML', () => {
      const filename = '<img src=x onerror="alert(1)">guide.pdf'
      const { container } = renderPanel(success(withSources('A [1].', [src(1, true, { filename })])))
      expect(within(card(1)).getByText(filename)).toBeInTheDocument()
      expect(container.querySelector('img')).toBeNull()
    })

    it.each([
      ['an empty sources array', []],
      ['a missing sources field', undefined],
    ])('explains when there are no sources (%s), without empty cards', (_name, sources) => {
      renderPanel(
        success({ ...withSources('An answer [1].', []), sources: sources as unknown as SourceRecord[], citation_status: 'invalid' }),
      )

      expect(
        within(sourcesRegion()).getByText(
          'No source details were returned for this answer, so it cannot be checked against the documents.',
        ),
      ).toBeInTheDocument()
      expect(within(sourcesRegion()).queryByRole('list')).not.toBeInTheDocument()
      expect(screen.getByRole('heading', { name: 'Sources' })).toBeInTheDocument()
      // "[1]" has no source to point to, so it stays text.
      expect(screen.queryByRole('link')).not.toBeInTheDocument()
    })

    it('leaves out incomplete source records and says so', () => {
      renderPanel(
        success(
          withSources('A [1].', [
            src(1, true),
            { ...src(2, false), filename: '' },
            { ...src(3, false), source_id: 'x' as unknown as number },
          ]),
        ),
      )

      expect(cards()).toHaveLength(1)
      expect(screen.getByText('2 sources could not be shown because their details were incomplete.')).toBeInTheDocument()
    })

    it.each([
      ['valid', 'All references in the answer match a source below', []],
      ['partially_valid', 'Some references in the answer do not match any source below', ['[7]']],
      ['invalid', 'No reference in the answer matches a source below', ['[7]', '[1-3]']],
      ['missing', 'The answer does not refer to any source below', []],
    ] as const)('summarises citation status "%s"', (citationStatus, label, invalid) => {
      const cited = citationStatus === 'valid' || citationStatus === 'partially_valid'
      renderPanel(
        success(
          withSources('An answer [1] [7].', [src(1, cited)], {
            citation_status: citationStatus,
            invalid_citations: [...invalid],
          }),
        ),
      )

      const region = sourcesRegion()
      expect(within(region).getByText(`${label}.`)).toBeInTheDocument()
      expect(within(region).getByText(/does not prove that the answer is correct or complete/)).toBeInTheDocument()
      if (invalid.length) {
        expect(within(region).getByText(invalid.join(', '))).toBeInTheDocument()
      } else {
        expect(within(region).queryByText('Unmatched references:')).not.toBeInTheDocument()
      }
    })

    it('lists at most 10 unmatched references and counts the rest', () => {
      const invalid = Array.from({ length: 12 }, (_, i) => `[${i + 20}]`)
      renderPanel(
        success(withSources('An answer.', [src(1, false)], { citation_status: 'invalid', invalid_citations: invalid })),
      )
      expect(screen.getByText(`${invalid.slice(0, 10).join(', ')} and 2 more`, { exact: false })).toBeInTheDocument()
    })

    it.each([
      ['missing (null)', null],
      ['unknown', 'some_future_status'],
    ])('treats a %s citation status as unavailable, with a caution', (_name, citationStatus) => {
      renderPanel(
        success(withSources('An answer [1].', [src(1, true)], { citation_status: citationStatus as CitationStatus })),
      )

      expect(within(sourcesRegion()).getByText('The citation check result is not available.')).toBeInTheDocument()
      expect(screen.getByText('Check this answer carefully')).toBeInTheDocument()
      expect(
        screen.getByText(
          'The citation check result is not available, so this answer could not be checked against its sources.',
        ),
      ).toBeInTheDocument()
      expect(liveRegion()).toHaveTextContent('Answer ready, with a caution: check this answer carefully.')
    })

    it.each(['constructor', 'toString', '__proto__', 'hasOwnProperty'])(
      'treats citation status %j as unavailable, in the panel and in SourceList itself',
      (citationStatus) => {
        const { unmount } = renderPanel(
          success(withSources('An answer [1].', [src(1, true)], { citation_status: citationStatus as CitationStatus })),
        )
        expect(within(sourcesRegion()).getByText('The citation check result is not available.')).toBeInTheDocument()
        unmount()

        render(
          <SourceList
            sources={[{ sourceId: 1, filename: 'test-guide-1.pdf', pageNumber: 2, cited: true, origin: null }]}
            skipped={0}
            citationStatus={citationStatus as CitationStatus}
            unmatched={[]}
            hasLinks={false}
            cardId={(n) => `test-card-${n}`}
            headingId="test-sources-heading"
          />,
        )
        expect(screen.getByText('The citation check result is not available.')).toBeInTheDocument()
      },
    )

    it('links verified [n] references to their own source card', () => {
      renderPanel(success(withSources('Switch off power [1]. Move up [2][1].', [src(1, true), src(2, true)])))

      const links = screen.getAllByRole('link')
      expect(links.map((l) => l.textContent)).toEqual(['[1]', '[2]', '[1]'])
      expect(links[0]).toHaveAccessibleName('Source 1: test-guide-1.pdf, page 2')
      expect(links[1]).toHaveAccessibleName('Source 2: test-guide-2.pdf, page 4')
      expect(links[0].getAttribute('href')).toBe(`#${card(1).id}`)
      expect(links[1].getAttribute('href')).toBe(`#${card(2).id}`)
      expect(links[2].getAttribute('href')).toBe(`#${card(1).id}`)
      // The answer text itself is unchanged.
      expect(screen.getByText(hasExactText('Switch off power [1]. Move up [2][1].'))).toBeInTheDocument()
    })

    it('does not link references the backend did not verify', () => {
      renderPanel(
        success(
          withSources('Cited [1], uncited source [2], unknown [7], malformed [1-3], link [1](x).', [src(1, true), src(2, false)], {
            citation_status: 'partially_valid',
            invalid_citations: ['[7]', '[1-3]'],
          }),
        ),
      )

      // Only the first [1]: "[1](x)" is a Markdown link to the backend, not a citation.
      expect(screen.getAllByRole('link').map((l) => l.textContent)).toEqual(['[1]'])
    })

    it('does not link when the backend data is inconsistent', () => {
      // cited_source_ids says 2, but source 2 is not marked cited.
      renderPanel(success(withSources('A [2].', [src(2, false)], { cited_source_ids: [2], citation_status: 'valid' })))
      expect(screen.queryByRole('link')).not.toBeInTheDocument()
    })

    it('renders no external links: every link stays on the page', () => {
      renderPanel(success(withSources('A [1] [2].', [src(1, true), src(2, true)])))
      for (const link of screen.getAllByRole('link')) {
        expect(link.getAttribute('href')).toMatch(/^#/)
        expect(link).not.toHaveAttribute('target')
      }
    })

    it('moves focus to the source card when a reference is activated, by mouse or keyboard', async () => {
      const user = userEvent.setup()
      renderPanel(success(withSources('A [1]. B [2].', [src(1, true), src(2, true)])))
      const [first, second] = screen.getAllByRole('link')

      await user.click(second)
      expect(card(2)).toHaveFocus()

      first.focus()
      await user.keyboard('{Enter}')
      expect(card(1)).toHaveFocus()
      // Cards are focus targets only, not extra tab stops.
      expect(card(1)).toHaveAttribute('tabindex', '-1')
    })

    it('uses unique, URL-safe element IDs', () => {
      renderPanel(success(withSources('A [1].', [src(1, true), src(2, true)])))
      const ids = [...document.querySelectorAll('[id]')].map((el) => el.id)
      expect(new Set(ids).size).toBe(ids.length)
      for (const c of cards()) expect(c.id).toMatch(/^answer-[A-Za-z0-9_-]+-source-\d+$/)
    })

    it('is not a live region and adds no announcements', () => {
      renderPanel(success(withSources('A [1].', [src(1, true)])))
      const region = sourcesRegion()
      expect(region.closest('[aria-live], [role="status"], [role="alert"]')).toBeNull()
      expect(within(region).queryAllByRole('status')).toHaveLength(0)
      expect(screen.getAllByRole('status')).toEqual([liveRegion()])
    })

    it('keeps long filenames from overflowing narrow screens', () => {
      const filename = `${'very-long-file-name-'.repeat(8)}.pdf`
      renderPanel(success(withSources('A [1].', [src(1, true, { filename })])))
      expect(within(card(1)).getByText(filename)).toHaveClass('[overflow-wrap:anywhere]')
    })
  })

  describe('statuses without an answer', () => {
    it.each([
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

    it.each(['constructor', 'toString', '__proto__', 'hasOwnProperty'])(
      'falls back safely for status %j, which is also an inherited object property name',
      (status) => {
        renderPanel(success(notAnswered(status as AskStatus, 'A message from a newer backend.')))
        expect(screen.getByText('No answer available')).toBeInTheDocument()
        expect(screen.getByText('A message from a newer backend.')).toBeInTheDocument()
        expect(liveRegion()).toHaveTextContent('No answer given: No answer available. A message from a newer backend.')
      },
    )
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
