import { useId, useState } from 'react'
import { BookOpenCheck, MessageSquareText, Send } from 'lucide-react'

import { QUESTION_MAX_LENGTH } from '../api/types'
import { Button } from '../components/ui/Button'
import { Card } from '../components/ui/Card'
import { Notice } from '../components/ui/Notice'
import { PageHeader } from '../components/ui/PageHeader'
import { cn } from '../lib/cn'

/**
 * Ask page (M2A: layout and form only).
 *
 * Sending questions to POST /api/ask and showing the answer with its cited
 * sources is implemented in M2B, so the submit button is disabled for now.
 */
export function AskPage() {
  const [question, setQuestion] = useState('')
  const questionId = useId()
  const hintId = useId()
  const countId = useId()
  const pendingId = useId()

  const length = question.length
  const tooLong = length > QUESTION_MAX_LENGTH

  return (
    <>
      <title>Ask a question · SafeLanka AI</title>

      <PageHeader
        title="Ask a preparedness question"
        description="Ask about floods, landslides, cyclones and other hazards in Sri Lanka. Answers are drawn only from official documents in the knowledge base, with their sources."
      />

      <div className="grid gap-6 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <div className="space-y-6">
          <Card aria-labelledby={`${questionId}-label`}>
            <form noValidate onSubmit={(event) => event.preventDefault()}>
              <label id={`${questionId}-label`} htmlFor={questionId} className="block text-base font-semibold text-slate-900">
                Your question
              </label>
              <p id={hintId} className="mt-1 text-sm text-slate-600">
                English, Sinhala or Tamil. For example: “What should I do when a flood warning is issued?”
              </p>

              <textarea
                id={questionId}
                value={question}
                onChange={(event) => setQuestion(event.target.value)}
                rows={5}
                aria-describedby={`${hintId} ${countId}`}
                aria-invalid={tooLong}
                className={cn(
                  'mt-3 block w-full resize-y rounded-lg border bg-white px-3.5 py-3 text-base text-slate-900',
                  'placeholder:text-slate-400 focus:outline-2 focus:outline-offset-0',
                  tooLong ? 'border-red-500 focus:outline-red-600' : 'border-slate-300 focus:outline-brand-600',
                )}
                placeholder="Type your question here"
              />

              <div className="mt-2 flex flex-wrap items-center justify-between gap-3">
                <p
                  id={countId}
                  aria-live="polite"
                  className={cn('text-sm', tooLong ? 'font-medium text-red-700' : 'text-slate-500')}
                >
                  {tooLong
                    ? `${length - QUESTION_MAX_LENGTH} characters over the ${QUESTION_MAX_LENGTH}-character limit`
                    : `${length} / ${QUESTION_MAX_LENGTH} characters`}
                </p>

                <Button type="submit" disabled aria-describedby={pendingId}>
                  <Send aria-hidden="true" className="size-4" />
                  Ask
                </Button>
              </div>
              <p id={pendingId} className="mt-3 text-sm text-slate-500">
                Sending questions will be enabled in the next update.
              </p>
            </form>
          </Card>

          <Card aria-labelledby="answer-heading">
            <h2 id="answer-heading" className="flex items-center gap-2 text-base font-semibold text-slate-900">
              <MessageSquareText aria-hidden="true" className="size-5 text-brand-700" />
              Answer
            </h2>
            <div className="mt-4 rounded-lg border border-dashed border-slate-300 px-4 py-10 text-center text-sm text-slate-500">
              Your answer and the sources it is based on will appear here.
            </div>
          </Card>
        </div>

        <aside aria-labelledby="how-heading" className="space-y-6">
          <Card>
            <h2 id="how-heading" className="flex items-center gap-2 text-base font-semibold text-slate-900">
              <BookOpenCheck aria-hidden="true" className="size-5 text-brand-700" />
              How answers work
            </h2>
            <ul className="mt-3 list-disc space-y-2 pl-5 text-sm text-slate-700">
              <li>Relevant passages are found in the uploaded official documents.</li>
              <li>The answer uses only those passages and cites them as [1], [2] …</li>
              <li>Each citation is checked against the sources actually used.</li>
              <li>If the documents do not cover your question, you will be told so instead of given a guess.</li>
            </ul>
          </Card>

          <Notice tone="warning" title="In an emergency">
            Follow instructions from the Disaster Management Centre and your local authorities. SafeLanka AI
            does not issue live alerts.
          </Notice>
        </aside>
      </div>
    </>
  )
}
