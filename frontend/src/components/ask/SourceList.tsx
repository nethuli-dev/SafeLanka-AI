import { CircleCheck, CircleMinus, FileText, Info, TriangleAlert, type LucideIcon } from 'lucide-react'

import type { CitationStatus } from '../../api/types'
import type { Messages } from '../../i18n/messages'
import { useI18n } from '../../i18n/useI18n'
import { cn } from '../../lib/cn'
import type { DisplaySource } from '../../lib/sources'

/** Most unmatched references listed by text; the rest are counted. */
const MAX_UNMATCHED_SHOWN = 10

/** Icons for the citation check results (backend citation_service); their text is in the dictionary. */
const CITATION_CHECK_ICONS: Record<CitationStatus, LucideIcon> = {
  valid: CircleCheck,
  partially_valid: TriangleAlert,
  invalid: TriangleAlert,
  missing: TriangleAlert,
}

/** "Source n: file, page p". The file name is never translated. */
function sourceLabel(source: DisplaySource, messages: Messages): string {
  return source.pageNumber === null
    ? messages.sources.sourceName(source.sourceId, source.filename)
    : messages.sources.sourceNameWithPage(source.sourceId, source.filename, source.pageNumber)
}

/** Move to a source card: scroll it into view and focus it (it has tabIndex -1). */
function showSourceCard(cardId: string) {
  const card = document.getElementById(cardId)
  if (!card) return
  const reduceMotion = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false
  card.scrollIntoView?.({ behavior: reduceMotion ? 'auto' : 'smooth', block: 'nearest' })
  card.focus({ preventScroll: true })
}

/** A verified [n] reference in the answer, linking to its source card. */
export function CitationLink({ source, text, cardId }: { source: DisplaySource; text: string; cardId: string }) {
  const { messages } = useI18n()
  return (
    <a
      href={`#${cardId}`}
      aria-label={sourceLabel(source, messages)}
      onClick={(event) => {
        event.preventDefault()
        showSourceCard(cardId)
      }}
      className="rounded-sm font-semibold text-brand-700 underline decoration-brand-300 underline-offset-2 hover:text-brand-900 hover:decoration-brand-700"
    >
      {text}
    </a>
  )
}

function CitationCheck({
  status,
  unmatched,
}: {
  status: CitationStatus | null
  unmatched: string[]
}) {
  const { messages } = useI18n()
  const t = messages.sources
  // Own keys only: a status such as "constructor" must not match Object.prototype.
  const known = status !== null && Object.hasOwn(CITATION_CHECK_ICONS, status)
  const Icon = known ? CITATION_CHECK_ICONS[status] : Info
  const label = known ? t.check[status] : t.check.unavailable
  const shown = unmatched.slice(0, MAX_UNMATCHED_SHOWN)
  const more = unmatched.length - shown.length

  return (
    <div className="space-y-1 text-sm text-slate-700">
      <p className="flex items-start gap-2">
        <Icon aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-slate-500" />
        <span>
          <span className="font-medium">{t.checkLabel}</span>
          {label}.
        </span>
      </p>
      {shown.length > 0 && (
        <p className="pl-6 [overflow-wrap:anywhere]">
          <span className="font-medium">{t.unmatchedLabel}</span>
          {shown.join(', ')}
          {more > 0 && t.andMore(more)}
        </p>
      )}
      <p className="pl-6 text-slate-500">{t.checkDisclaimer}</p>
    </div>
  )
}

function SourceCard({ source, cardId }: { source: DisplaySource; cardId: string }) {
  const { messages } = useI18n()
  const t = messages.sources
  return (
    <li
      id={cardId}
      tabIndex={-1}
      // Read when a reference in the answer moves focus here.
      aria-label={`${sourceLabel(source, messages)}, ${source.cited ? t.citedState : t.notCitedState}`}
      className="scroll-mt-24 scroll-mb-6 rounded-xl border border-slate-200 bg-white p-4 shadow-sm transition-colors hover:border-brand-300 focus:outline-2 focus:outline-offset-2 focus:outline-brand-600"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="rounded-md bg-navy-950 px-2 py-0.5 font-mono text-xs font-semibold text-cyan-200">
          [{source.sourceId}]
        </span>
        <span
          className={cn(
            'inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium',
            source.cited ? 'bg-emerald-50 text-emerald-800' : 'bg-slate-100 text-slate-600',
          )}
        >
          {source.cited ? (
            <CircleCheck aria-hidden="true" className="size-3.5" />
          ) : (
            <CircleMinus aria-hidden="true" className="size-3.5" />
          )}
          {source.cited ? t.cited : t.notCited}
        </span>
      </div>
      <p className="mt-3 flex items-start gap-2 font-medium text-slate-900">
        <FileText aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-brand-700" />
        <span className="[overflow-wrap:anywhere]">{source.filename}</span>
      </p>
      {source.pageNumber !== null && <p className="mt-1 pl-6 text-sm text-slate-600">{t.page(source.pageNumber)}</p>}
    </li>
  )
}

interface SourceListProps {
  sources: DisplaySource[]
  /** Records left out because they were incomplete. */
  skipped: number
  citationStatus: CitationStatus | null
  unmatched: string[]
  /** Whether any reference in the answer links to a card. */
  hasLinks: boolean
  cardId: (sourceId: number) => string
  headingId: string
}

/**
 * The sources of an answer: the document passages that were sent to the AI.
 *
 * Shows only what the backend returns for each (number, filename, page and
 * whether the answer cites it). Not a live region: the answer announcer
 * already reports that the answer is ready.
 */
export function SourceList({ sources, skipped, citationStatus, unmatched, hasLinks, cardId, headingId }: SourceListProps) {
  const { messages } = useI18n()
  const t = messages.sources
  return (
    <section aria-labelledby={headingId} className="space-y-3">
      <h3 id={headingId} className="flex items-center gap-2 text-sm font-semibold text-slate-900">
        <FileText aria-hidden="true" className="size-4 text-brand-700" />
        {/* One text node, so the accessible name is exactly "Sources (n)". */}
        {sources.length > 0 ? t.headingWithCount(sources.length) : t.heading}
      </h3>

      {sources.length === 0 ? (
        <p className="text-sm text-slate-700">{t.none}</p>
      ) : (
        <>
          <p className="text-sm text-slate-600">
            {/* One text node, as before: the hint is a second sentence of the same paragraph. */}
            {hasLinks ? `${t.intro} ${t.linkHint}` : t.intro}
          </p>
          <CitationCheck status={citationStatus} unmatched={unmatched} />
          <ol role="list" className="grid gap-3 sm:grid-cols-2">
            {sources.map((source) => (
              <SourceCard key={source.sourceId} source={source} cardId={cardId(source.sourceId)} />
            ))}
          </ol>
        </>
      )}

      {skipped > 0 && (
        <p className="text-sm text-slate-600">{t.skipped(skipped)}</p>
      )}
    </section>
  )
}
