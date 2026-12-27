import { useId, useState, type FormEvent } from 'react'
import { LoaderCircle, Search, X } from 'lucide-react'
import { Link } from 'react-router'

import { SEARCH_QUERY_MAX_LENGTH, TOP_K_DEFAULT, TOP_K_MAX, TOP_K_MIN } from '../api/types'
import { DocumentCatalogue } from '../components/search/DocumentCatalogue'
import { SearchResultsPanel } from '../components/search/SearchResultsPanel'
import { Button } from '../components/ui/Button'
import { Card } from '../components/ui/Card'
import { Notice } from '../components/ui/Notice'
import { PageHeader } from '../components/ui/PageHeader'
import { TranslationNotice } from '../components/ui/TranslationNotice'
import { useCancelFocusReturn } from '../hooks/useCancelFocusReturn'
import { useSearch } from '../hooks/useSearch'
import { en } from '../i18n/messages/en'
import { useI18n } from '../i18n/useI18n'
import { cn } from '../lib/cn'
import { isDocumentUploadEnabled } from '../lib/features'

// English texts, kept for tests and other modules; the page shows the selected language.
export const EMPTY_QUERY_MESSAGE = en.search.emptyError
// A literal (not a call) for fast refresh; a test checks it equals en.search.tooLongError.
export const QUERY_TOO_LONG_MESSAGE = `Please shorten your search to ${SEARCH_QUERY_MAX_LENGTH} characters or fewer.`

/** Which input problem is shown: kept as a kind, so it follows a language change. */
type InputError = 'empty' | 'tooLong'

const RESULT_COUNTS = Array.from({ length: TOP_K_MAX - TOP_K_MIN + 1 }, (_, index) => TOP_K_MIN + index)

/**
 * Knowledge Library (/search): finds passages in the uploaded documents with POST /api/search.
 *
 * Shows the documents' own text in ranked order; it does not generate an
 * answer. Similarity scores are used only for ordering and never shown. Below
 * the search, the documents prepared for the demonstration are listed.
 */
export function SearchPage() {
  const [query, setQuery] = useState('')
  const [topK, setTopK] = useState(TOP_K_DEFAULT)
  const [inputError, setInputError] = useState<InputError | null>(null)
  const { state, search, cancel, isLoading } = useSearch()
  const { messages } = useI18n()
  const t = messages.search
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
      setInputError('empty')
      return
    }
    // Same limit as the backend, counted on the text as typed (what the counter shows).
    if (tooLong) {
      setInputError('tooLong')
      return
    }
    setInputError(null)
    void search(trimmed, topK)
  }

  return (
    <>
      <title>{messages.common.pageTitle(t.pageTitle)}</title>

      <PageHeader title={t.heading} description={t.description} />

      <div className="grid grid-cols-[minmax(0,1fr)] gap-6 xl:grid-cols-[minmax(0,1fr)_20rem]">
        <div className="space-y-6">
          <Card aria-labelledby={`${queryId}-label`}>
            <form noValidate role="search" aria-labelledby={`${queryId}-label`} onSubmit={handleSubmit}>
              <label id={`${queryId}-label`} htmlFor={queryId} className="block text-base font-semibold text-ink">
                {t.queryLabel}
              </label>
              <p id={hintId} className="mt-1 text-sm text-soft">
                {t.queryHint}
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
                  'mt-3 block w-full rounded-lg border bg-surface px-3.5 py-2.5 text-base text-ink',
                  'placeholder:text-faint read-only:bg-sunken focus:outline-2 focus:outline-offset-0',
                  tooLong || inputError
                    ? 'border-danger focus:outline-danger'
                    : 'border-field focus:outline-accent',
                )}
                placeholder={t.placeholder}
              />

              <p
                id={countId}
                aria-live="polite"
                className={cn('mt-2 text-sm', tooLong ? 'font-medium text-danger' : 'text-soft')}
              >
                {tooLong
                  ? messages.common.charactersOver(length - SEARCH_QUERY_MAX_LENGTH, SEARCH_QUERY_MAX_LENGTH)
                  : messages.common.charactersUsed(length, SEARCH_QUERY_MAX_LENGTH)}
              </p>

              <div className="mt-4 flex flex-wrap items-end justify-between gap-3">
                <div>
                  <label htmlFor={topKId} className="block text-sm font-medium text-ink">
                    {t.resultCountLabel}
                  </label>
                  <select
                    id={topKId}
                    value={topK}
                    disabled={isLoading}
                    onChange={(event) => setTopK(Number(event.target.value))}
                    className="mt-1 rounded-lg border border-field bg-surface px-3 py-2 text-sm text-ink focus:outline-2 focus:outline-accent disabled:bg-sunken"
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
                      {messages.common.cancel}
                    </Button>
                  )}
                  {/* aria-disabled, not disabled: the button keeps keyboard focus while searching. */}
                  <Button ref={submitRef} type="submit" aria-disabled={isLoading}>
                    {isLoading ? (
                      <LoaderCircle aria-hidden="true" className="size-4 motion-safe:animate-spin" />
                    ) : (
                      <Search aria-hidden="true" className="size-4" />
                    )}
                    {isLoading ? t.submitting : t.submit}
                  </Button>
                </div>
              </div>

              {inputError && (
                <p id={inputErrorId} role="alert" className="mt-3 text-sm font-medium text-danger">
                  {inputError === 'empty' ? t.emptyError : t.tooLongError(SEARCH_QUERY_MAX_LENGTH)}
                </p>
              )}
            </form>
          </Card>

          <Card aria-labelledby="search-results-heading">
            <h2 id="search-results-heading" className="mb-4 text-base font-semibold text-ink">
              {t.resultsHeading}
            </h2>
            <SearchResultsPanel state={state} uploadEnabled={isDocumentUploadEnabled()} />
          </Card>
        </div>

        <aside aria-labelledby="search-how-heading" className="space-y-6">
          <Card>
            <h2 id="search-how-heading" className="text-base font-semibold text-ink">
              {t.howHeading}
            </h2>
            <ul className="mt-3 list-disc space-y-2 pl-5 text-sm text-ink">
              <li>{t.how1}</li>
              <li>{t.how2}</li>
              <li>
                {t.how3BeforeLink}
                <Link to="/ask" className="font-medium text-accent underline underline-offset-2 hover:text-accent-strong">
                  {t.how3Link}
                </Link>
                {t.how3AfterLink}
              </li>
            </ul>
          </Card>

          <Notice tone="emergency" title={messages.emergency.title} announce={false}>
            {messages.emergency.body}
          </Notice>

          <TranslationNotice />
        </aside>
      </div>

      <DocumentCatalogue uploadEnabled={isDocumentUploadEnabled()} />
    </>
  )
}
