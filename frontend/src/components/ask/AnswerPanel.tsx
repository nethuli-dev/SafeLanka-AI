import { useId } from 'react'
import { LoaderCircle, MessageSquareText, Sparkles } from 'lucide-react'

import type { AskResponse, AskStatus, CitationStatus } from '../../api/types'
import type { AskState } from '../../hooks/useAskQuestion'
import { linkableSourceIds, unmatchedCitations, usableSources } from '../../lib/sources'
import { Notice } from '../ui/Notice'
import { FormattedAnswer } from './FormattedAnswer'
import { CitationLink, SourceList } from './SourceList'

type NotAnsweredStatus = Exclude<AskStatus, 'answered'>

/**
 * Headings for the statuses where no answer was given. The text under them is
 * the backend's own fixed message (`response.answer`), shown unchanged.
 */
const NOT_ANSWERED: Record<NotAnsweredStatus, { title: string; tone: 'info' | 'warning' }> = {
  no_documents: { title: 'The knowledge base has no documents yet', tone: 'warning' },
  no_relevant_evidence: { title: 'No relevant information found', tone: 'info' },
  evidence_too_large: { title: 'Please narrow your question', tone: 'info' },
  insufficient_evidence: { title: 'Not enough information to answer', tone: 'warning' },
}

// Used if the backend adds a status this version does not know.
const UNKNOWN_STATUS = { title: 'No answer available', tone: 'info' } as const

function notAnsweredInfo(status: AskStatus) {
  // Own keys only: a status such as "constructor" must not match Object.prototype.
  return Object.hasOwn(NOT_ANSWERED, status) ? NOT_ANSWERED[status as NotAnsweredStatus] : UNKNOWN_STATUS
}

/**
 * Cautions for answers whose [n] citations could not all be matched to the
 * passages sent to the AI (backend citation_service). "valid" needs none.
 */
const CITATION_CAUTIONS: Partial<Record<CitationStatus, string>> = {
  partially_valid:
    'Some of the source references in this answer do not match the document passages it was given, so parts of it could not be checked.',
  invalid:
    'None of the source references in this answer match the document passages it was given, so it could not be checked against them.',
  missing:
    'This answer does not reference the document passages it was given, so it could not be checked against them.',
}

const CITATION_STATUSES: readonly CitationStatus[] = ['valid', 'partially_valid', 'invalid', 'missing']

/** The citation status if it is one the backend defines, otherwise null. */
function knownCitationStatus(response: AskResponse): CitationStatus | null {
  return CITATION_STATUSES.includes(response.citation_status as CitationStatus) ? response.citation_status : null
}

function citationCaution(response: AskResponse): string | undefined {
  const status = knownCitationStatus(response)
  if (status === null) {
    // Missing or unrecognised: the answer was not shown to be checked, so say so.
    return 'The citation check result is not available, so this answer could not be checked against its sources.'
  }
  return CITATION_CAUTIONS[status]
}

/** Short text for the live region: what changed, not the whole answer. */
function announcementFor(state: AskState): string {
  switch (state.phase) {
    case 'idle':
    case 'error': // the error notice is announced as an alert
      return ''
    case 'loading':
      return 'Searching for an answer. This can take a moment.'
    case 'cancelled':
      return 'Request cancelled. Your question is still in the question box.'
    case 'success': {
      const { response } = state
      if (response.status === 'answered') {
        return citationCaution(response)
          ? 'Answer ready, with a caution: check this answer carefully.'
          : 'Answer ready. It is shown in the Answer section.'
      }
      return `No answer given: ${notAnsweredInfo(response.status).title}. ${response.answer}`
    }
  }
}

function AskedQuestion({ question }: { question: string }) {
  return (
    <div className="rounded-lg bg-slate-50 px-4 py-3">
      <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Your question</p>
      <p className="mt-1 whitespace-pre-wrap break-words text-sm text-slate-800">{question}</p>
    </div>
  )
}

function AnsweredResult({ question, response }: { question: string; response: AskResponse }) {
  const caution = citationCaution(response)
  // Element IDs must be unique on the page and usable in a URL fragment.
  const idPrefix = `answer-${useId().replace(/[^A-Za-z0-9_-]/g, '')}`
  const cardId = (sourceId: number) => `${idPrefix}-source-${sourceId}`
  const { sources, skipped } = usableSources(response.sources)
  const linkable = linkableSourceIds(response, sources)
  const sourcesById = new Map(sources.map((source) => [source.sourceId, source]))

  return (
    <article aria-labelledby="ai-answer-heading" className="space-y-5">
      <AskedQuestion question={question} />

      <div>
        <h3 id="ai-answer-heading" className="mb-3 flex items-center gap-2 text-sm font-semibold text-brand-800">
          <Sparkles aria-hidden="true" className="size-4" />
          AI-generated answer
        </h3>
        <FormattedAnswer
          text={response.answer}
          citations={{
            linkable,
            render: (sourceId, text, key) => {
              const source = sourcesById.get(sourceId)
              return source ? <CitationLink key={key} source={source} text={text} cardId={cardId(sourceId)} /> : text
            },
          }}
        />
      </div>

      {caution && (
        <Notice tone="warning" title="Check this answer carefully" announce={false}>
          {caution}
        </Notice>
      )}

      <SourceList
        sources={sources}
        skipped={skipped}
        citationStatus={knownCitationStatus(response)}
        unmatched={unmatchedCitations(response.invalid_citations)}
        hasLinks={linkable.size > 0}
        cardId={cardId}
        headingId={`${idPrefix}-sources-heading`}
      />

      <div className="space-y-1 border-t border-slate-200 pt-4 text-sm text-slate-600">
        <p>
          Generated by AI from the official documents in the knowledge base. It is not an official warning or
          instruction. In an emergency, follow the Disaster Management Centre and your local authorities.
        </p>
      </div>
    </article>
  )
}

function NotAnsweredResult({ question, response }: { question: string; response: AskResponse }) {
  const { title, tone } = notAnsweredInfo(response.status)

  return (
    <div className="space-y-4">
      <AskedQuestion question={question} />
      <Notice tone={tone} title={title} announce={false}>
        <p>{response.answer}</p>
        <p className="mt-2 font-medium">SafeLanka AI did not provide an answer to this question.</p>
      </Notice>
      <p className="text-sm text-slate-600">
        For urgent safety information, follow official announcements from the Disaster Management Centre and your
        local authorities.
      </p>
    </div>
  )
}

function PanelContent({ state }: { state: AskState }) {
  switch (state.phase) {
    case 'idle':
      return (
        <div className="flex flex-col items-center gap-2 rounded-lg border border-dashed border-slate-300 px-4 py-10 text-center text-sm text-slate-500">
          <MessageSquareText aria-hidden="true" className="size-6 text-slate-400" />
          <p>Your answer and the sources it is based on will appear here.</p>
        </div>
      )

    case 'loading':
      return (
        <div className="space-y-3 rounded-lg border border-brand-200 bg-brand-50 p-4 text-sm text-brand-900">
          <p className="flex items-center gap-2 font-semibold">
            <LoaderCircle aria-hidden="true" className="size-5 shrink-0 motion-safe:animate-spin" />
            Searching the official documents and preparing an answer…
          </p>
          <p>
            This usually takes a few seconds. The first question after the server restarts can take longer while
            the search model loads.
          </p>
          <div aria-hidden="true" className="space-y-2 pt-1 motion-safe:animate-pulse">
            <div className="h-2.5 w-11/12 rounded-full bg-brand-100" />
            <div className="h-2.5 w-4/5 rounded-full bg-brand-100" />
            <div className="h-2.5 w-2/3 rounded-full bg-brand-100" />
          </div>
        </div>
      )

    case 'cancelled':
      return (
        <Notice tone="info" title="Request cancelled" announce={false}>
          Your question is still in the box above, so you can ask it again when you are ready.
        </Notice>
      )

    case 'error':
      return (
        <Notice tone="error" title="Your question could not be answered">
          <p>{state.error.message}</p>
          <p className="mt-1">Your question has been kept, so you can try again.</p>
        </Notice>
      )

    case 'success':
      return state.response.status === 'answered' ? (
        <AnsweredResult question={state.question} response={state.response} />
      ) : (
        <NotAnsweredResult question={state.question} response={state.response} />
      )
  }
}

/**
 * The answer area of the Ask page, for every phase of a request.
 *
 * One live region stays in the page and announces each change in a short
 * sentence, so screen-reader users hear the result without focus being moved.
 * Errors are announced by their alert instead.
 */
export function AnswerPanel({ state }: { state: AskState }) {
  return (
    <>
      <p role="status" aria-atomic="true" className="sr-only" data-testid="answer-announcer">
        {announcementFor(state)}
      </p>
      <PanelContent state={state} />
    </>
  )
}
