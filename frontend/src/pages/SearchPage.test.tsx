import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { toApiError } from '../api/errors'
import { searchKnowledgeBase } from '../api/search'
import type { SearchResponse, SearchResult } from '../api/types'
import { cancelFailure, httpFailure, networkFailure, timeoutFailure } from '../test/axiosErrors'
import { EMPTY_QUERY_MESSAGE, QUERY_TOO_LONG_MESSAGE, SearchPage } from './SearchPage'

// The API boundary: no request ever leaves the test.
vi.mock('../api/search', () => ({ searchKnowledgeBase: vi.fn() }))
const searchMock = vi.mocked(searchKnowledgeBase)

const LONG_PASSAGE = `Prepare an emergency kit with water and food. ${'Keep important documents in a waterproof bag. '.repeat(12)}Final sentence of the passage.`

function result(overrides: Partial<SearchResult> = {}): SearchResult {
  return {
    text: 'Move to higher ground when a flood warning is issued.',
    filename: 'test-flood-guide.pdf',
    page_number: 4,
    document_id: '6f1c2a9e-0000-4000-8000-000000000001',
    chunk_id: 'page-4-chunk-1',
    score: 0.8731,
    ...overrides,
  }
}

function response(results: SearchResult[], message = 'Search completed successfully.'): SearchResponse {
  return { query: 'flood', top_k: 5, total_results: results.length, results, message }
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

function mockPendingUntilAborted() {
  searchMock.mockImplementation(
    (_request, signal) =>
      new Promise((_resolve, reject) => {
        signal?.addEventListener('abort', () => reject(toApiError(cancelFailure(), 'knowledge-base')))
      }),
  )
}

function setup() {
  const user = userEvent.setup()
  const view = render(
    <MemoryRouter>
      <SearchPage />
    </MemoryRouter>,
  )
  const searchbox = screen.getByRole('searchbox', { name: 'Search terms' })
  const searchButton = () => screen.getByRole('button', { name: /^Search/ })
  const announcer = () => screen.getByTestId('search-announcer')
  const resultsRegion = () => screen.getByRole('region', { name: 'Results' })
  return {
    user,
    view,
    searchbox,
    searchButton,
    announcer,
    resultsRegion,
    async type(text: string) {
      await user.click(searchbox)
      await user.paste(text)
    },
  }
}

beforeEach(() => {
  searchMock.mockReset()
})

afterEach(() => {
  vi.unstubAllEnvs()
})

describe('SearchPage', () => {
  it('starts with an empty results area, default 5 results and nothing announced', () => {
    const { searchButton, announcer, resultsRegion } = setup()
    expect(screen.getByRole('search', { name: 'Search terms' })).toBeInTheDocument()
    expect(screen.getByRole('combobox', { name: 'Number of results' })).toHaveValue('5')
    expect(searchButton()).toHaveAttribute('aria-disabled', 'false')
    expect(within(resultsRegion()).getByText('Matching passages from the uploaded documents will appear here.')).toBeInTheDocument()
    expect(announcer).not.toThrow()
    expect(announcer()).toHaveTextContent(/^$/)
  })

  it('offers 1 to 10 results', () => {
    setup()
    const options = within(screen.getByRole('combobox', { name: 'Number of results' })).getAllByRole('option')
    expect(options.map((option) => option.textContent)).toEqual(['1', '2', '3', '4', '5', '6', '7', '8', '9', '10'])
  })

  it('labels each result with who published it, and says nothing when that is not recorded', async () => {
    searchMock.mockResolvedValue(
      response([result({ origin: 'international' }), result({ origin: 'sri_lanka' }), result()]),
    )
    const { user, type, searchButton, resultsRegion } = setup()

    await type('flood')
    await user.click(searchButton())

    const cards = await within(resultsRegion()).findAllByRole('listitem')
    expect(cards).toHaveLength(3)
    expect(within(cards[0]).getByText('International reference, not Sri Lankan guidance')).toBeInTheDocument()
    expect(within(cards[1]).getByText('Published in Sri Lanka')).toBeInTheDocument()
    expect(cards[2]).not.toHaveTextContent(/Sri Lanka/)
  })

  describe('validation', () => {
    it('sends the trimmed query and the chosen number of results', async () => {
      searchMock.mockResolvedValue(response([result()]))
      const { user, type, searchButton } = setup()

      await type('  flood evacuation  ')
      await user.selectOptions(screen.getByRole('combobox', { name: 'Number of results' }), '8')
      await user.click(searchButton())

      expect(searchMock).toHaveBeenCalledOnce()
      expect(searchMock).toHaveBeenCalledWith({ query: 'flood evacuation', top_k: 8 }, expect.any(AbortSignal))
    })

    it('submits with Enter in the search box', async () => {
      searchMock.mockResolvedValue(response([result()]))
      const { user, type } = setup()

      await type('flood')
      await user.keyboard('{Enter}')

      expect(searchMock).toHaveBeenCalledWith({ query: 'flood', top_k: 5 }, expect.any(AbortSignal))
    })

    it.each([
      ['empty', ''],
      ['whitespace-only', '   \t  '],
    ])('rejects an %s query without calling the API', async (_name, text) => {
      const { user, type, searchbox, searchButton } = setup()

      if (text) await type(text)
      await user.click(searchButton())

      expect(screen.getByRole('alert')).toHaveTextContent(EMPTY_QUERY_MESSAGE)
      expect(searchbox).toHaveAttribute('aria-invalid', 'true')
      expect(searchbox).toHaveAccessibleDescription(expect.stringContaining(EMPTY_QUERY_MESSAGE))
      expect(searchMock).not.toHaveBeenCalled()
    })

    it('counts characters over the limit with singular and plural wording', async () => {
      const { type } = setup()

      await type('a'.repeat(1001))
      expect(screen.getByText('1 character over the 1000-character limit')).toBeInTheDocument()
      await type('a')
      expect(screen.getByText('2 characters over the 1000-character limit')).toBeInTheDocument()
      expect(screen.queryByText(/1 characters/)).not.toBeInTheDocument()
    })

    it('accepts 1,000 characters and rejects 1,001', async () => {
      searchMock.mockResolvedValue(response([]))
      const { user, type, searchbox, searchButton } = setup()

      await type('a'.repeat(1001))
      expect(screen.getByText('1 character over the 1000-character limit')).toBeInTheDocument()
      await user.click(searchButton())
      expect(screen.getByRole('alert')).toHaveTextContent(QUERY_TOO_LONG_MESSAGE)
      expect(searchMock).not.toHaveBeenCalled()

      await user.type(searchbox, '{Backspace}')
      expect(screen.queryByRole('alert')).not.toBeInTheDocument()
      expect(screen.getByText('1000 / 1000 characters')).toBeInTheDocument()
      await user.click(searchButton())
      expect(searchMock).toHaveBeenCalledOnce()
      expect(searchMock.mock.lastCall?.[0].query).toHaveLength(1000)
    })
  })

  describe('results', () => {
    it('shows ranked cards with filename, page and passage, and no score or IDs', async () => {
      searchMock.mockResolvedValue(
        response([
          result(),
          result({ text: 'Second passage.', filename: 'test-cyclone-guide.pdf', page_number: null }),
          result({ text: 'Third passage.', filename: 'test-landslide-guide.pdf', page_number: 12 }),
        ]),
      )
      const { user, type, searchButton, resultsRegion, announcer } = setup()

      await type('flood')
      await user.click(searchButton())

      const list = await within(resultsRegion()).findByRole('list')
      const cards = within(list).getAllByRole('listitem')
      expect(cards).toHaveLength(3)
      expect(within(cards[0]).getByRole('heading', { level: 3 })).toHaveAccessibleName('Result 1: test-flood-guide.pdf')
      expect(within(cards[1]).getByRole('heading', { level: 3 })).toHaveAccessibleName('Result 2: test-cyclone-guide.pdf')
      expect(within(cards[2]).getByRole('heading', { level: 3 })).toHaveAccessibleName('Result 3: test-landslide-guide.pdf')
      expect(within(cards[0]).getByText('Page 4')).toBeInTheDocument()
      expect(cards[1]).not.toHaveTextContent(/page/i)
      expect(within(cards[0]).getByText('Move to higher ground when a flood warning is issued.')).toBeInTheDocument()
      expect(within(resultsRegion()).getByText('3 matching passages')).toBeInTheDocument()
      expect(announcer()).toHaveTextContent('3 matching passages found.')

      // Raw similarity, document IDs and chunk IDs are never shown.
      const text = resultsRegion().textContent ?? ''
      expect(text).not.toMatch(/0\.87|87%|score|similarity|confidence|6f1c2a9e|page-4-chunk-1/i)
    })

    it('says "1 matching passage" for a single result', async () => {
      searchMock.mockResolvedValue(response([result()]))
      const { user, type, searchButton, announcer } = setup()
      await type('flood')
      await user.click(searchButton())
      expect(await screen.findByText('1 matching passage')).toBeInTheDocument()
      expect(announcer()).toHaveTextContent('1 matching passage found.')
    })

    it('renders passage text and filenames as text, never as HTML', async () => {
      const passage = '<script>alert(1)</script><img src=x onerror="alert(2)"> Stay indoors.'
      const filename = '<b>guide</b>.pdf'
      searchMock.mockResolvedValue(response([result({ text: passage, filename })]))
      const { user, type, searchButton, view } = setup()

      await type('flood')
      await user.click(searchButton())

      expect(await screen.findByText(passage)).toBeInTheDocument()
      expect(screen.getByText(filename)).toBeInTheDocument()
      expect(view.container.querySelector('script, img, b')).toBeNull()
    })

    it('keeps paragraph breaks in passages', async () => {
      searchMock.mockResolvedValue(response([result({ text: 'First line.\nSecond line.' })]))
      const { user, type, searchButton } = setup()
      await type('flood')
      await user.click(searchButton())
      const passage = await screen.findByText((_, el) => el?.tagName === 'P' && el.textContent === 'First line.\nSecond line.')
      expect(passage).toHaveClass('whitespace-pre-line')
    })

    it('shortens long passages and expands and collapses them from the keyboard', async () => {
      searchMock.mockResolvedValue(response([result({ text: LONG_PASSAGE })]))
      const { user, type, searchButton } = setup()

      await type('flood')
      await user.click(searchButton())

      const toggle = await screen.findByRole('button', { name: 'Show full passage, result 1' })
      const passage = document.getElementById(toggle.getAttribute('aria-controls')!)!
      expect(toggle).toHaveAttribute('aria-expanded', 'false')
      expect(passage.textContent!.endsWith('…')).toBe(true)
      expect(passage).not.toHaveTextContent('Final sentence of the passage.')

      toggle.focus()
      await user.keyboard('{Enter}')
      expect(toggle).toHaveAttribute('aria-expanded', 'true')
      expect(toggle).toHaveAccessibleName('Show less, result 1')
      expect(passage).toHaveTextContent('Final sentence of the passage.')
      expect(toggle).toHaveFocus()

      await user.keyboard(' ')
      expect(toggle).toHaveAttribute('aria-expanded', 'false')
      expect(passage).not.toHaveTextContent('Final sentence of the passage.')
    })

    it('has no toggle for short passages', async () => {
      searchMock.mockResolvedValue(response([result()]))
      const { user, type, searchButton } = setup()
      await type('flood')
      await user.click(searchButton())
      await within(screen.getByRole('region', { name: 'Results' })).findByRole('list')
      expect(screen.queryByRole('button', { name: /Show full passage/ })).not.toBeInTheDocument()
    })

    it('labels a missing filename honestly and skips results without text', async () => {
      searchMock.mockResolvedValue(response([result({ filename: '' }), result({ text: '' }), result({ text: 'Third.' })]))
      const { user, type, searchButton } = setup()

      await type('flood')
      await user.click(searchButton())

      const cards = within(await within(screen.getByRole('region', { name: 'Results' })).findByRole('list')).getAllByRole('listitem')
      expect(cards).toHaveLength(2)
      expect(within(cards[0]).getByRole('heading')).toHaveAccessibleName('Result 1: Document name not available')
      // Rank keeps the backend order: the skipped result was number 2.
      expect(within(cards[1]).getByRole('heading')).toHaveAccessibleName('Result 3: test-flood-guide.pdf')
      expect(screen.getByText('1 result could not be shown because its text was missing.')).toBeInTheDocument()
    })
  })

  describe('backend messages', () => {
    it('explains when the knowledge base has no documents (uploads hidden)', async () => {
      // Explicit, so a developer's .env.local cannot change what this test checks.
      vi.stubEnv('VITE_ENABLE_DOCUMENT_UPLOAD', 'false')
      searchMock.mockResolvedValue(response([], 'No knowledge collection found. Upload a PDF document first.'))
      const { user, type, searchButton, announcer } = setup()

      await type('flood')
      await user.click(searchButton())

      expect(await screen.findByText('The knowledge base has no documents yet')).toBeInTheDocument()
      expect(announcer()).toHaveTextContent('No results: the knowledge base has no documents yet.')
      expect(screen.queryByRole('link', { name: 'Add documents' })).not.toBeInTheDocument()
    })

    it('links to the Documents page for an empty knowledge base when uploads are enabled', async () => {
      vi.stubEnv('VITE_ENABLE_DOCUMENT_UPLOAD', 'true')
      searchMock.mockResolvedValue(response([], 'No knowledge collection found. Upload a PDF document first.'))
      const { user, type, searchButton } = setup()

      await type('flood')
      await user.click(searchButton())

      expect(await screen.findByRole('link', { name: 'Add documents' })).toHaveAttribute('href', '/documents')
    })

    it('explains when nothing matches', async () => {
      searchMock.mockResolvedValue(response([], 'No matching results found.'))
      const { user, type, searchButton, announcer } = setup()

      await type('volcano')
      await user.click(searchButton())

      expect(await screen.findByText('No matching passages found')).toBeInTheDocument()
      expect(screen.getByText('No passages in the uploaded documents match your search. Try different or fewer words.')).toBeInTheDocument()
      expect(announcer()).toHaveTextContent('No matching passages found.')
      expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    })

    it('shows an unrecognised empty-result message as plain text', async () => {
      searchMock.mockResolvedValue(response([], 'A message from a newer backend.'))
      const { user, type, searchButton } = setup()
      await type('flood')
      await user.click(searchButton())
      expect(await screen.findByText('A message from a newer backend.')).toBeInTheDocument()
    })

    it('says so when results arrive without any usable text', async () => {
      searchMock.mockResolvedValue(response([result({ text: '' })]))
      const { user, type, searchButton } = setup()
      await type('flood')
      await user.click(searchButton())
      expect(await screen.findByText('Results could not be shown')).toBeInTheDocument()
    })
  })

  describe('loading, errors and cancellation', () => {
    it('shows the loading state, keeps focus on Search and sends only one request', async () => {
      const pending = deferred<SearchResponse>()
      searchMock.mockReturnValue(pending.promise)
      const { user, type, searchbox, searchButton, announcer } = setup()

      await type('flood')
      await user.click(searchButton())

      expect(screen.getByText('Searching the uploaded documents…')).toBeInTheDocument()
      expect(announcer()).toHaveTextContent('Searching the knowledge base.')
      expect(searchButton()).toHaveAttribute('aria-disabled', 'true')
      expect(searchButton()).toHaveTextContent('Searching…')
      expect(searchButton()).toHaveFocus()
      expect(searchbox).toHaveAttribute('readonly')
      expect(screen.getByRole('combobox', { name: 'Number of results' })).toBeDisabled()

      await user.dblClick(searchButton())
      await user.keyboard('{Enter}')
      expect(searchMock).toHaveBeenCalledOnce()

      pending.resolve(response([result()]))
      await within(screen.getByRole('region', { name: 'Results' })).findByRole('list')
      expect(searchButton()).toHaveAttribute('aria-disabled', 'false')
      expect(searchButton()).toHaveFocus()
    })

    it.each([
      ['HTTP 503', httpFailure(503, { detail: 'The knowledge base is temporarily unavailable.' }), 'The knowledge base is temporarily unavailable. Please try again later.'],
      ['HTTP 500', httpFailure(500, { detail: 'An unexpected error occurred while searching the knowledge base.' }), 'The server ran into a problem. Please try again.'],
      ['HTTP 502', httpFailure(502, '<html>502 Bad Gateway nginx</html>'), 'The knowledge base is temporarily unavailable. Please try again later.'],
      ['HTTP 504', httpFailure(504, '<html>504 Gateway Time-out</html>'), 'The knowledge base is temporarily unavailable. Please try again later.'],
      ['HTTP 422', httpFailure(422, { detail: [{ type: 'value_error', loc: ['body', 'query'], msg: 'x', input: 'PRIVATE QUERY' }] }), 'Please check your input and try again.'],
      ['a network failure', networkFailure(), 'Cannot reach the SafeLanka AI server. Check your connection and try again.'],
      ['a timeout', timeoutFailure(), 'The server took too long to respond. Please try again.'],
    ])('shows a safe message for %s and keeps the search terms', async (_name, failure, message) => {
      searchMock.mockRejectedValue(toApiError(failure, 'knowledge-base'))
      const { user, type, searchbox, searchButton, announcer } = setup()

      await type('flood warning')
      await user.click(searchButton())

      const alert = await screen.findByRole('alert')
      expect(alert).toHaveTextContent('The search could not be completed')
      expect(alert).toHaveTextContent(message)
      expect(alert).not.toHaveTextContent(/PRIVATE QUERY|AI service|nginx|Gateway/)
      expect(searchbox).toHaveValue('flood warning')
      expect(announcer()).toHaveTextContent(/^$/)
    })

    it('cancels without an error, keeps the terms and returns focus to Search', async () => {
      mockPendingUntilAborted()
      const { user, type, searchbox, searchButton, announcer } = setup()

      await type('flood')
      await user.click(searchButton())
      const signal = searchMock.mock.lastCall![1]!
      await user.tab({ shift: true })
      expect(screen.getByRole('button', { name: 'Cancel' })).toHaveFocus()
      await user.keyboard('{Enter}')

      expect(signal.aborted).toBe(true)
      expect(await screen.findByText('Search cancelled')).toBeInTheDocument()
      expect(announcer()).toHaveTextContent('Search cancelled. Your search terms are still in the search box.')
      expect(screen.queryByRole('alert')).not.toBeInTheDocument()
      expect(searchbox).toHaveValue('flood')
      expect(searchButton()).toHaveFocus()
    })

    it('ignores a response that arrives after cancelling', async () => {
      const pending = deferred<SearchResponse>()
      searchMock.mockReturnValue(pending.promise)
      const { user, type, searchButton } = setup()

      await type('flood')
      await user.click(searchButton())
      await user.click(screen.getByRole('button', { name: 'Cancel' }))
      pending.resolve(response([result()]))

      expect(await screen.findByText('Search cancelled')).toBeInTheDocument()
      await waitFor(() => expect(within(screen.getByRole('region', { name: 'Results' })).queryByRole('list')).not.toBeInTheDocument())
    })

    it('aborts the search when the page is closed', async () => {
      mockPendingUntilAborted()
      const { user, type, searchButton, view } = setup()

      await type('flood')
      await user.click(searchButton())
      const signal = searchMock.mock.lastCall![1]!
      view.unmount()

      expect(signal.aborted).toBe(true)
    })
  })

  it('has one status live region; notices and cards are not live', async () => {
    searchMock.mockResolvedValue(response([result(), result({ text: LONG_PASSAGE })]))
    const { user, type, searchButton, announcer } = setup()
    expect(screen.getAllByRole('status')).toEqual([announcer()])

    await type('flood')
    await user.click(searchButton())
    await within(screen.getByRole('region', { name: 'Results' })).findByRole('list')

    expect(screen.getAllByRole('status')).toEqual([announcer()])
    expect(screen.getByText('In an emergency').closest('[role], [aria-live]')).toBeNull()
  })
})
