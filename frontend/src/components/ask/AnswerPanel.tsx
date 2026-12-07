import { LoaderCircle } from 'lucide-react'

import type { AskResponse, AskStatus } from '../../api/types'
import type { AskState } from '../../hooks/useAskQuestion'
import { Notice } from '../ui/Notice'

/**
 * Headings for the statuses where no answer was generated. The text under
 * them is the backend's own fixed message (`response.answer`).
 */
const NOT_ANSWERED: Record<Exclude<AskStatus, 'answered'>, { title: string; tone: 'info' | 'warning' }> = {
  no_documents: { title: 'The knowledge base has no documents yet', tone: 'warning' },
  no_relevant_evidence: { title: 'No relevant information found', tone: 'info' },
  evidence_too_large: { title: 'Please narrow your question', tone: 'info' },
  insufficient_evidence: { title: 'Not enough information to answer', tone: 'info' },
}

function AskedQuestion({ question }: { question: string }) {
  return (
    <p className="text-sm text-slate-600">
      <span className="font-medium text-slate-800">Your question: </span>
      <span className="whitespace-pre-wrap break-words">{question}</span>
    </p>
  )
}

function AnswerResult({ question, response }: { question: string; response: AskResponse }) {
  if (response.status === 'answered') {
    return (
      <div className="space-y-4">
        <AskedQuestion question={question} />
        <div className="whitespace-pre-wrap break-words text-base leading-relaxed text-slate-900">
          {response.answer}
        </div>
        <p className="text-sm text-slate-500">Detailed sources and citations will be shown here in the next update.</p>
      </div>
    )
  }

  // Fallback keeps the page working if the backend adds a status this version does not know.
  const notAnswered = NOT_ANSWERED[response.status] ?? { title: 'No answer available', tone: 'info' }
  return (
    <div className="space-y-4">
      <AskedQuestion question={question} />
      <Notice tone={notAnswered.tone} title={notAnswered.title}>
        {response.answer}
      </Notice>
    </div>
  )
}

/** The answer area of the Ask page, for every phase of a request. */
export function AnswerPanel({ state }: { state: AskState }) {
  switch (state.phase) {
    case 'idle':
      return (
        <div className="rounded-lg border border-dashed border-slate-300 px-4 py-10 text-center text-sm text-slate-500">
          Your answer and the sources it is based on will appear here.
        </div>
      )

    case 'loading':
      return (
        <div role="status" className="space-y-2 rounded-lg border border-brand-200 bg-brand-50 p-4 text-sm text-brand-900">
          <p className="flex items-center gap-2 font-semibold">
            <LoaderCircle aria-hidden="true" className="size-5 shrink-0 motion-safe:animate-spin" />
            Searching the official documents and preparing an answer…
          </p>
          <p>
            This usually takes a few seconds. The first question after the server restarts can take longer while
            the search model loads.
          </p>
        </div>
      )

    case 'cancelled':
      return (
        <Notice tone="info" title="Request cancelled">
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
      return <AnswerResult question={state.question} response={state.response} />
  }
}
