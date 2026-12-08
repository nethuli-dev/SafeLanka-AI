import { useEffect, useId, useRef, useState, type FormEvent } from 'react'
import { BookOpenCheck, LoaderCircle, MessageSquareText, Send, X } from 'lucide-react'

import { QUESTION_MAX_LENGTH } from '../api/types'
import { AnswerPanel } from '../components/ask/AnswerPanel'
import { Button } from '../components/ui/Button'
import { Card } from '../components/ui/Card'
import { Notice } from '../components/ui/Notice'
import { PageHeader } from '../components/ui/PageHeader'
import { useAskQuestion } from '../hooks/useAskQuestion'
import { cn } from '../lib/cn'

export const EMPTY_QUESTION_MESSAGE = 'Please enter a question.'
export const QUESTION_TOO_LONG_MESSAGE = `Please shorten your question to ${QUESTION_MAX_LENGTH} characters or fewer.`

/**
 * Ask page: sends the question to POST /api/ask and shows the result.
 *
 * The question text is never cleared, so it can be edited and asked again
 * after a failure or a cancellation. Detailed source and citation display
 * comes in M2B.2/M2B.3.
 */
export function AskPage() {
  const [question, setQuestion] = useState('')
  const [inputError, setInputError] = useState<string | null>(null)
  const { state, ask, cancel, isLoading } = useAskQuestion()
  const questionId = useId()
  const hintId = useId()
  const countId = useId()
  const inputErrorId = useId()
  const askButtonRef = useRef<HTMLButtonElement>(null)
  // Whether keyboard/pointer focus is on Cancel, which disappears when the request ends.
  const cancelHasFocusRef = useRef(false)

  const length = question.length
  const tooLong = length > QUESTION_MAX_LENGTH

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (isLoading) return

    const trimmed = question.trim()
    if (!trimmed) {
      setInputError(EMPTY_QUESTION_MESSAGE)
      return
    }
    // Same limit as the backend, counted on the text as typed (what the counter shows).
    if (tooLong) {
      setInputError(QUESTION_TOO_LONG_MESSAGE)
      return
    }
    setInputError(null)
    void ask(trimmed)
  }

  // When the request ends (answer, error or cancel) the Cancel button goes
  // away. If it had focus and focus has now fallen back to the page, put it on
  // Ask instead of losing it. Focus is never taken from anywhere else (such as
  // the question box), so typing is not interrupted.
  useEffect(() => {
    if (isLoading || !cancelHasFocusRef.current) return
    cancelHasFocusRef.current = false
    const active = document.activeElement
    if (active === null || active === document.body) {
      askButtonRef.current?.focus()
    }
  }, [isLoading])

  return (
    <>
      <title>Ask a question · SafeLanka AI</title>

      <PageHeader
        title="Ask a preparedness question"
        description="Ask about floods, landslides, cyclones and other hazards in Sri Lanka. Answers are AI-generated using available knowledge-base information, and show the sources they used."
      />

      <div className="grid gap-6 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <div className="space-y-6">
          <Card aria-labelledby={`${questionId}-label`}>
            <form noValidate onSubmit={handleSubmit}>
              <label id={`${questionId}-label`} htmlFor={questionId} className="block text-base font-semibold text-slate-900">
                Your question
              </label>
              <p id={hintId} className="mt-1 text-sm text-slate-600">
                English, Sinhala or Tamil. For example: “What should I do when a flood warning is issued?”
              </p>

              <textarea
                id={questionId}
                value={question}
                onChange={(event) => {
                  setQuestion(event.target.value)
                  setInputError(null)
                }}
                readOnly={isLoading}
                rows={5}
                aria-describedby={[hintId, countId, inputError && inputErrorId].filter(Boolean).join(' ')}
                aria-invalid={tooLong || inputError !== null}
                className={cn(
                  'mt-3 block w-full resize-y rounded-lg border bg-white px-3.5 py-3 text-base text-slate-900',
                  'placeholder:text-slate-400 read-only:bg-slate-50 focus:outline-2 focus:outline-offset-0',
                  tooLong || inputError
                    ? 'border-red-500 focus:outline-red-600'
                    : 'border-slate-300 focus:outline-brand-600',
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
                    ? `${length - QUESTION_MAX_LENGTH} ${length - QUESTION_MAX_LENGTH === 1 ? 'character' : 'characters'} over the ${QUESTION_MAX_LENGTH}-character limit`
                    : `${length} / ${QUESTION_MAX_LENGTH} characters`}
                </p>

                <div className="flex items-center gap-2">
                  {isLoading && (
                    <Button
                      variant="secondary"
                      onClick={cancel}
                      onFocus={() => {
                        cancelHasFocusRef.current = true
                      }}
                      onBlur={(event) => {
                        // Some browsers blur an element as it is removed (relatedTarget null);
                        // only a move to another element clears the flag.
                        if (event.relatedTarget) cancelHasFocusRef.current = false
                      }}
                    >
                      <X aria-hidden="true" className="size-4" />
                      Cancel
                    </Button>
                  )}
                  {/* aria-disabled, not disabled: the button keeps keyboard focus while the request runs. */}
                  <Button ref={askButtonRef} type="submit" aria-disabled={isLoading}>
                    {isLoading ? (
                      <LoaderCircle aria-hidden="true" className="size-4 motion-safe:animate-spin" />
                    ) : (
                      <Send aria-hidden="true" className="size-4" />
                    )}
                    {isLoading ? 'Asking…' : 'Ask'}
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

          <Card aria-labelledby="answer-heading">
            <h2 id="answer-heading" className="flex items-center gap-2 text-base font-semibold text-slate-900">
              <MessageSquareText aria-hidden="true" className="size-5 text-brand-700" />
              Answer
            </h2>
            <div className="mt-4">
              <AnswerPanel state={state} />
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
              <li>Relevant passages are retrieved from the knowledge base, which is intended to contain trusted disaster-preparedness resources.</li>
              <li>The answer uses only those passages and cites them as [1], [2] …</li>
              <li>Each citation is checked against the sources actually used.</li>
              <li>If the documents do not cover your question, you will be told so instead of given a guess.</li>
            </ul>
          </Card>

          <Notice tone="warning" title="In an emergency" announce={false}>
            Follow instructions from the Disaster Management Centre and your local authorities. SafeLanka AI
            does not issue live alerts.
          </Notice>
        </aside>
      </div>
    </>
  )
}
