import { useId, useState } from 'react'
import { ChevronDown, ChevronUp, FileText } from 'lucide-react'

import { en } from '../../i18n/messages/en'
import { useI18n } from '../../i18n/useI18n'
import { passagePreview, type DisplaySearchResult } from '../../lib/searchResults'

/** Shown when the stored filename is missing; clearly not a real filename (English; the card shows the selected language). */
export const UNKNOWN_DOCUMENT = en.searchResults.unknownDocument

/**
 * One matching passage: its rank, document, page and text.
 *
 * The passage is rendered as text, never as HTML. Long passages start
 * shortened; the toggle shows the full text. No similarity score is shown.
 */
export function SearchResultCard({ result }: { result: DisplaySearchResult }) {
  const [expanded, setExpanded] = useState(false)
  const { messages } = useI18n()
  const t = messages.searchResults
  const passageId = useId()
  const preview = passagePreview(result.text)
  const documentName = result.filename ?? t.unknownDocument

  return (
    <li className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm transition-colors hover:border-brand-300 sm:p-5">
      <div className="flex items-start gap-3">
        <span
          aria-hidden="true"
          className="flex size-7 shrink-0 items-center justify-center rounded-full bg-navy-950 text-sm font-semibold text-cyan-200"
        >
          {result.rank}
        </span>
        <div className="min-w-0 flex-1 space-y-2">
          {/* aria-label: one string, so the name is exactly "Result n: document". */}
          <h3
            aria-label={t.resultName(result.rank, documentName)}
            className="flex items-start gap-2 font-medium text-slate-900"
          >
            <FileText aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-brand-700" />
            <span className={result.filename ? '[overflow-wrap:anywhere]' : 'italic text-slate-600'}>{documentName}</span>
          </h3>
          {result.pageNumber !== null && <p className="text-sm text-slate-600">{t.page(result.pageNumber)}</p>}

          <p id={passageId} className="whitespace-pre-line text-sm leading-6 text-slate-800 [overflow-wrap:anywhere]">
            {preview && !expanded ? preview : result.text}
          </p>

          {preview && (
            <button
              type="button"
              aria-expanded={expanded}
              aria-controls={passageId}
              aria-label={t.toggleName(expanded, result.rank)}
              onClick={() => setExpanded((value) => !value)}
              className="inline-flex min-h-6 items-center gap-1 rounded-sm text-sm font-semibold text-brand-700 hover:text-brand-900"
            >
              {expanded ? (
                <ChevronUp aria-hidden="true" className="size-4" />
              ) : (
                <ChevronDown aria-hidden="true" className="size-4" />
              )}
              {expanded ? t.showLess : t.showFull}
            </button>
          )}
        </div>
      </div>
    </li>
  )
}
