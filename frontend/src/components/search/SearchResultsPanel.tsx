import { LoaderCircle, Search } from 'lucide-react'
import { Link } from 'react-router'

import { SEARCH_MESSAGES, type SearchResponse } from '../../api/types'
import type { SearchState } from '../../hooks/useSearch'
import { usableSearchResults } from '../../lib/searchResults'
import { Notice } from '../ui/Notice'
import { SearchResultCard } from './SearchResultCard'

function passages(count: number) {
  return count === 1 ? '1 matching passage' : `${count} matching passages`
}

/** Short text for the live region: what changed, not the results themselves. */
function announcementFor(state: SearchState): string {
  switch (state.phase) {
    case 'idle':
    case 'error': // the error notice is announced as an alert
      return ''
    case 'loading':
      return 'Searching the knowledge base.'
    case 'cancelled':
      return 'Search cancelled. Your search terms are still in the search box.'
    case 'success': {
      const { results } = usableSearchResults(state.response.results)
      if (results.length > 0) return `${passages(results.length)} found.`
      if (state.response.message === SEARCH_MESSAGES.noCollection) return 'No results: the knowledge base has no documents yet.'
      return 'No matching passages found.'
    }
  }
}

function NoResults({ response, uploadEnabled }: { response: SearchResponse; uploadEnabled: boolean }) {
  const hadResults = Array.isArray(response.results) && response.results.length > 0

  if (response.message === SEARCH_MESSAGES.noCollection) {
    return (
      <Notice tone="warning" title="The knowledge base has no documents yet" announce={false}>
        <p>There is nothing to search until official documents have been added.</p>
        {uploadEnabled && (
          <p className="mt-2">
            <Link to="/documents" className="font-semibold underline underline-offset-2">
              Add documents
            </Link>
          </p>
        )}
      </Notice>
    )
  }
  if (hadResults) {
    return (
      <Notice tone="warning" title="Results could not be shown" announce={false}>
        The matching passages were returned without their text, so they cannot be displayed.
      </Notice>
    )
  }
  return (
    <Notice tone="info" title="No matching passages found" announce={false}>
      {response.message === SEARCH_MESSAGES.noResults
        ? 'No passages in the uploaded documents match your search. Try different or fewer words.'
        : response.message}
    </Notice>
  )
}

function Results({ state, uploadEnabled }: { state: Extract<SearchState, { phase: 'success' }>; uploadEnabled: boolean }) {
  const { results, skipped } = usableSearchResults(state.response.results)
  if (results.length === 0) return <NoResults response={state.response} uploadEnabled={uploadEnabled} />

  return (
    <div className="space-y-4">
      <p className="text-sm text-slate-700">
        <span className="font-semibold">{passages(results.length)}</span> for{' '}
        <span className="[overflow-wrap:anywhere]">“{state.query}”</span>, best match first.
      </p>
      <ol role="list" className="space-y-3">
        {results.map((result) => (
          <SearchResultCard key={result.rank} result={result} />
        ))}
      </ol>
      {skipped > 0 && (
        <p className="text-sm text-slate-600">
          {skipped === 1
            ? '1 result could not be shown because its text was missing.'
            : `${skipped} results could not be shown because their text was missing.`}
        </p>
      )}
    </div>
  )
}

function PanelContent({ state, uploadEnabled }: { state: SearchState; uploadEnabled: boolean }) {
  switch (state.phase) {
    case 'idle':
      return (
        <div className="flex flex-col items-center gap-2 rounded-lg border border-dashed border-slate-300 px-4 py-10 text-center text-sm text-slate-500">
          <Search aria-hidden="true" className="size-6 text-slate-400" />
          <p>Matching passages from the uploaded documents will appear here.</p>
        </div>
      )
    case 'loading':
      return (
        <div className="rounded-lg border border-brand-200 bg-brand-50 p-4 text-sm text-brand-900">
          <p className="flex items-center gap-2 font-semibold">
            <LoaderCircle aria-hidden="true" className="size-5 shrink-0 motion-safe:animate-spin" />
            Searching the uploaded documents…
          </p>
          <p className="mt-2">
            The first search after the server restarts can take longer while the search model loads.
          </p>
        </div>
      )
    case 'cancelled':
      return (
        <Notice tone="info" title="Search cancelled" announce={false}>
          Your search terms are still in the box above, so you can search again when you are ready.
        </Notice>
      )
    case 'error':
      return (
        <Notice tone="error" title="The search could not be completed">
          <p>{state.error.message}</p>
          <p className="mt-1">Your search terms have been kept, so you can try again.</p>
        </Notice>
      )
    case 'success':
      return <Results state={state} uploadEnabled={uploadEnabled} />
  }
}

/**
 * The results area of the Search page. One live region announces each change
 * briefly; result cards are not announced one by one.
 */
export function SearchResultsPanel({ state, uploadEnabled }: { state: SearchState; uploadEnabled: boolean }) {
  return (
    <>
      <p role="status" aria-atomic="true" className="sr-only" data-testid="search-announcer">
        {announcementFor(state)}
      </p>
      <PanelContent state={state} uploadEnabled={uploadEnabled} />
    </>
  )
}
