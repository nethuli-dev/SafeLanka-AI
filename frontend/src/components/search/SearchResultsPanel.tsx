import { LoaderCircle, Search } from 'lucide-react'
import { Link } from 'react-router'

import { SEARCH_MESSAGES, type SearchResponse } from '../../api/types'
import type { SearchState } from '../../hooks/useSearch'
import type { Messages } from '../../i18n/messages'
import { localizeApiError } from '../../i18n/serverText'
import { useI18n } from '../../i18n/useI18n'
import { usableSearchResults } from '../../lib/searchResults'
import { Notice } from '../ui/Notice'
import { SearchResultCard } from './SearchResultCard'

/** Short text for the live region: what changed, not the results themselves. */
function announcementFor(state: SearchState, messages: Messages): string {
  const announce = messages.searchResults.announce
  switch (state.phase) {
    case 'idle':
    case 'error': // the error notice is announced as an alert
      return ''
    case 'loading':
      return announce.loading
    case 'cancelled':
      return announce.cancelled
    case 'success': {
      const { results } = usableSearchResults(state.response.results)
      if (results.length > 0) return announce.found(results.length)
      if (state.response.message === SEARCH_MESSAGES.noCollection) return announce.noDocuments
      return announce.none
    }
  }
}

function NoResults({ response, uploadEnabled }: { response: SearchResponse; uploadEnabled: boolean }) {
  const { language, messages } = useI18n()
  const t = messages.searchResults
  const hadResults = Array.isArray(response.results) && response.results.length > 0

  if (response.message === SEARCH_MESSAGES.noCollection) {
    return (
      <Notice tone="warning" title={t.noDocumentsTitle} announce={false}>
        <p>{t.noDocumentsBody}</p>
        {uploadEnabled && (
          <p className="mt-2">
            <Link to="/documents" className="font-semibold underline underline-offset-2">
              {t.addDocuments}
            </Link>
          </p>
        )}
      </Notice>
    )
  }
  if (hadResults) {
    return (
      <Notice tone="warning" title={t.unshowableTitle} announce={false}>
        {t.unshowableBody}
      </Notice>
    )
  }
  return (
    <Notice tone="info" title={t.noneTitle} announce={false}>
      {/* An unknown server message is shown in English only; other languages use the general text. */}
      {response.message === SEARCH_MESSAGES.noResults || language !== 'en' ? t.noneBody : response.message}
    </Notice>
  )
}

function Results({ state, uploadEnabled }: { state: Extract<SearchState, { phase: 'success' }>; uploadEnabled: boolean }) {
  const { messages } = useI18n()
  const t = messages.searchResults
  const { results, skipped } = usableSearchResults(state.response.results)
  if (results.length === 0) return <NoResults response={state.response} uploadEnabled={uploadEnabled} />

  return (
    <div className="space-y-4">
      {/* The count is bold; each language places the query before or after it. */}
      <p className="text-sm text-ink [overflow-wrap:anywhere]">
        {t.summaryBeforeCount(state.query)}
        <span className="font-semibold">{t.passages(results.length)}</span>
        {t.summaryAfterCount(state.query)}
      </p>
      <ol role="list" className="space-y-3">
        {results.map((result) => (
          <SearchResultCard key={result.rank} result={result} />
        ))}
      </ol>
      {skipped > 0 && (
        <p className="text-sm text-soft">{t.skipped(skipped)}</p>
      )}
    </div>
  )
}

function PanelContent({ state, uploadEnabled }: { state: SearchState; uploadEnabled: boolean }) {
  const { language, messages } = useI18n()
  const t = messages.searchResults
  switch (state.phase) {
    case 'idle':
      return (
        <div className="flex flex-col items-center gap-2 rounded-lg border border-dashed border-field bg-sunken px-4 py-10 text-center text-sm text-soft">
          <Search aria-hidden="true" className="size-6 text-faint" />
          <p>{t.idle}</p>
        </div>
      )
    case 'loading':
      return (
        <div className="rounded-lg border border-accent-line bg-accent-soft p-4 text-sm text-accent-ink">
          <p className="flex items-center gap-2 font-semibold">
            <LoaderCircle aria-hidden="true" className="size-5 shrink-0 motion-safe:animate-spin" />
            {t.loadingTitle}
          </p>
          <p className="mt-2">{t.loadingBody}</p>
        </div>
      )
    case 'cancelled':
      return (
        <Notice tone="info" title={t.cancelledTitle} announce={false}>
          {t.cancelledBody}
        </Notice>
      )
    case 'error':
      return (
        <Notice tone="error" title={t.errorTitle}>
          <p>{localizeApiError(state.error, language, messages)}</p>
          <p className="mt-1">{t.errorKept}</p>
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
  const { messages } = useI18n()
  return (
    <>
      <p role="status" aria-atomic="true" className="sr-only" data-testid="search-announcer">
        {announcementFor(state, messages)}
      </p>
      <PanelContent state={state} uploadEnabled={uploadEnabled} />
    </>
  )
}
