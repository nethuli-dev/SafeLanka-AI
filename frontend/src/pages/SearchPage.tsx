import { useId, useState, type FormEvent } from 'react'
import { Info, LoaderCircle, Search, X } from 'lucide-react'
import { Link } from 'react-router'

import { SEARCH_QUERY_MAX_LENGTH, TOP_K_DEFAULT, TOP_K_MAX, TOP_K_MIN } from '../api/types'
import { SearchResultsPanel } from '../components/search/SearchResultsPanel'
import { Button } from '../components/ui/Button'
import { Card } from '../components/ui/Card'
import { Notice } from '../components/ui/Notice'
import { PageHeader } from '../components/ui/PageHeader'
import { useCancelFocusReturn } from '../hooks/useCancelFocusReturn'
import { useSearch } from '../hooks/useSearch'
import { cn } from '../lib/cn'
import { isDocumentUploadEnabled } from '../lib/features'

export const EMPTY_QUERY_MESSAGE = 'Please enter something to search for.'
export const QUERY_TOO_LONG_MESSAGE = `Please shorten your search to ${SEARCH_QUERY_MAX_LENGTH} characters or fewer.`

const RESULT_COUNTS = Array.from({ length: TOP_K_MAX - TOP_K_MIN + 1 }, (_, index) => TOP_K_MIN + index)

/**
 * Search page: finds passages in the uploaded documents with POST /api/search.
 *
 * Shows the documents' own text in ranked order; it does not generate an
 * answer. Similarity scores are used only for ordering and never shown.
 */
export function SearchPage() {
  const [query, setQuery] = useState('')
  const [topK, setTopK] = useState(TOP_K_DEFAULT)
  const [inputError, setInputError] = useState<string | null>(null)
  const { state, search, cancel, isLoading } = useSearch()
  const { submitRef, cancelFocusProps } = useCancelFocusReturn(isLoading)
  const queryId = useId()
  const hintId = useId()
  const countId = useId()
  const topKId = useId()
  const inputErrorId = useId()

  const length = query.length
  const tooLong = length > SEARCH_QUERY_MAX_LENGTH

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (isLoading) return

    const trimmed = query.trim()
    if (!trimmed) {
      setInputError(EMPTY_QUERY_MESSAGE)
      return
    }
    // Same limit as the backend, counted on the text as typed (what the counter shows).
    if (tooLong) {
      setInputError(QUERY_TOO_LONG_MESSAGE)
      return
    }
    setInputError(null)
    void search(trimmed, topK)
  }

  return (
    <>
      <title>Search documents · SafeLanka AI</title>

      <PageHeader
        title="Search the documents"
        description="Find passages in the knowledge base. Search shows the documents' own text; it does not write an answer."
      />

      <div className="grid gap-6 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <div className="space-y-6">
          <Card aria-labelledby={`${queryId}-label`}>
            <form noValidate role="search" aria-labelledby={`${queryId}-label`} onSubmit={handleSubmit}>
              <label id={`${queryId}-label`} htmlFor={queryId} className="block text-base font-semibold text-slate-900">
                Search terms
              </label>
              <p id={hintId} className="mt-1 text-sm text-slate-600">
                Words or a short phrase, for example “flood evacuation” or “landslide warning signs”.
              </p>

              <input
                id={queryId}
                type="search"
                value={query}
                onChange={(event) => {
                  setQuery(event.target.value)
                  setInputError(null)
                }}
                readOnly={isLoading}
                aria-describedby={[hintId, countId, inputError && inputErrorId].filter(Boolean).join(' ')}
                aria-invalid={tooLong || inputError !== null}
                autoComplete="off"
                className={cn(
                  'mt-3 block w-full rounded-lg border bg-white px-3.5 py-2.5 text-base text-slate-900',
                  'placeholder:text-slate-400 read-only:bg-slate-50 focus:outline-2 focus:outline-offset-0',
                  tooLong || inputError
                    ? 'border-red-500 focus:outline-red-600'
                    : 'border-slate-300 focus:outline-brand-600',
                )}
                placeholder="Type what you are looking for"
              />

              <p
                id={countId}
                aria-live="polite"
                className={cn('mt-2 text-sm', tooLong ? 'font-medium text-red-700' : 'text-slate-500')}
              >
                {tooLong
                  ? `${length - SEARCH_QUERY_MAX_LENGTH} ${length - SEARCH_QUERY_MAX_LENGTH === 1 ? 'character' : 'characters'} over the ${SEARCH_QUERY_MAX_LENGTH}-character limit`
                  : `${length} / ${SEARCH_QUERY_MAX_LENGTH} characters`}
              </p>

              <div className="mt-4 flex flex-wrap items-end justify-between gap-3">
                <div>
                  <label htmlFor={topKId} className="block text-sm font-medium text-slate-800">
                    Number of results
                  </label>
                  <select
                    id={topKId}
                    value={topK}
                    disabled={isLoading}
                    onChange={(event) => setTopK(Number(event.target.value))}
                    className="mt-1 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:outline-2 focus:outline-brand-600 disabled:bg-slate-50"
                  >
                    {RESULT_COUNTS.map((count) => (
                      <option key={count} value={count}>
                        {count}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="flex items-center gap-2">
                  {isLoading && (
                    <Button variant="secondary" onClick={cancel} {...cancelFocusProps}>
                      <X aria-hidden="true" className="size-4" />
                      Cancel
                    </Button>
                  )}
                  {/* aria-disabled, not disabled: the button keeps keyboard focus while searching. */}
                  <Button ref={submitRef} type="submit" aria-disabled={isLoading}>
                    {isLoading ? (
                      <LoaderCircle aria-hidden="true" className="size-4 motion-safe:animate-spin" />
                    ) : (
                      <Search aria-hidden="true" className="size-4" />
                    )}
                    {isLoading ? 'Searching…' : 'Search'}
                  </Button>
                </div>
              </div>

              {inputError && (
                <p id={inputErrorId} role="alert" className="mt-3 text-sm font-medium text-red-700">
                  {inputError}
                </p>
              )}
            </form>
          </Card>

          <Card aria-labelledby="search-results-heading">
            <h2 id="search-results-heading" className="mb-4 text-base font-semibold text-slate-900">
              Results
            </h2>
            <SearchResultsPanel state={state} uploadEnabled={isDocumentUploadEnabled()} />
          </Card>
        </div>

        <aside aria-labelledby="search-how-heading" className="space-y-6">
          <Card>
            <h2 id="search-how-heading" className="flex items-center gap-2 text-base font-semibold text-slate-900">
              <Info aria-hidden="true" className="size-5 text-brand-700" />
              How search works
            </h2>
            <ul className="mt-3 list-disc space-y-2 pl-5 text-sm text-slate-700">
              <li>Search finds passages in the knowledge base that are closest to your wording. The knowledge base is intended to contain trusted disaster-preparedness resources.</li>
              <li>Results are numbered from the closest match. A higher place does not mean a passage is more accurate or up to date.</li>
              <li>
                Search shows the documents’ own words. For a written answer with its sources,{' '}
                <Link to="/" className="font-medium text-brand-700 underline underline-offset-2 hover:text-brand-900">
                  ask a question
                </Link>
                .
              </li>
            </ul>
          </Card>

          <Notice tone="warning" title="In an emergency" announce={false}>
            Follow instructions from the Disaster Management Centre and your local authorities. SafeLanka AI does not
            issue live alerts.
          </Notice>
        </aside>
      </div>
    </>
  )
}
