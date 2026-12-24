import { useEffect, useId, useRef, useState, type FormEvent } from 'react'
import { BookOpenCheck, LoaderCircle, MessageSquareText, Send, X } from 'lucide-react'

import { QUESTION_MAX_LENGTH } from '../api/types'
import { AnswerPanel } from '../components/ask/AnswerPanel'
import { TopicPicker } from '../components/ask/TopicPicker'
import { Button } from '../components/ui/Button'
import { Card } from '../components/ui/Card'
import { Notice } from '../components/ui/Notice'
import { PageHeader } from '../components/ui/PageHeader'
import { TranslationNotice } from '../components/ui/TranslationNotice'
import { useAskQuestion } from '../hooks/useAskQuestion'
import { en } from '../i18n/messages/en'
import { useI18n } from '../i18n/useI18n'
import { cn } from '../lib/cn'

// English texts, kept for tests and other modules; the page shows the selected language.
export const EMPTY_QUESTION_MESSAGE = en.ask.emptyError
// A literal (not a call) for fast refresh; a test checks it equals en.ask.tooLongError.
export const QUESTION_TOO_LONG_MESSAGE = `Please shorten your question to ${QUESTION_MAX_LENGTH} characters or fewer.`

/** Which input problem is shown: kept as a kind, so it follows a language change. */
type InputError = 'empty' | 'tooLong'

/**
 * Ask page: sends the question to POST /api/ask and shows the result.
 *
 * The question text is never cleared, so it can be edited and asked again
 * after a failure or a cancellation. Detailed source and citation display
 * comes in M2B.2/M2B.3.
 */
export function AskPage() {
  const [question, setQuestion] = useState('')
  const [inputError, setInputError] = useState<InputError | null>(null)
  const { state, ask, cancel, isLoading } = useAskQuestion()
  const { language, messages } = useI18n()
  const t = messages.ask
  const questionId = useId()
  const hintId = useId()
  const countId = useId()
  const inputErrorId = useId()
  const askButtonRef = useRef<HTMLButtonElement>(null)
  const questionRef = useRef<HTMLTextAreaElement>(null)
  // Whether keyboard/pointer focus is on Cancel, which disappears when the request ends.
  const cancelHasFocusRef = useRef(false)

  const length = question.length
  const tooLong = length > QUESTION_MAX_LENGTH

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (isLoading) return

    const trimmed = question.trim()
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
    // The interface language is the requested answer language.
    void ask(trimmed, language)
  }

  /** A topic's example question: put it in the box to edit or ask; nothing is sent yet. */
  function fillExampleQuestion(example: string) {
    if (isLoading) return
    setQuestion(example)
    setInputError(null)
    questionRef.current?.focus()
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
      <title>{messages.common.pageTitle(t.pageTitle)}</title>

      <PageHeader eyebrow={messages.layout.tagline} title={t.heading} description={t.description} />

      <div className="grid gap-6 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <div className="space-y-6">
          <Card aria-labelledby={`${questionId}-label`}>
            <form noValidate onSubmit={handleSubmit}>
              <label id={`${questionId}-label`} htmlFor={questionId} className="block text-base font-semibold text-slate-900">
                {t.questionLabel}
              </label>
              <p id={hintId} className="mt-1 text-sm text-slate-600">
                {t.questionHint}
              </p>

              <textarea
                ref={questionRef}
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
                  // scroll-mt: when a topic puts focus here, the box is not hidden under the sticky header.
                  'mt-3 block w-full scroll-mt-28 resize-y rounded-lg border bg-white px-3.5 py-3 text-base text-slate-900',
                  'placeholder:text-slate-400 read-only:bg-slate-50 focus:outline-2 focus:outline-offset-0',
                  tooLong || inputError
                    ? 'border-red-500 focus:outline-red-600'
                    : 'border-slate-300 focus:outline-brand-600',
                )}
                placeholder={t.placeholder}
              />

              <div className="mt-2 flex flex-wrap items-center justify-between gap-3">
                <p
                  id={countId}
                  aria-live="polite"
                  className={cn('text-sm', tooLong ? 'font-medium text-red-700' : 'text-slate-500')}
                >
                  {tooLong
                    ? messages.common.charactersOver(length - QUESTION_MAX_LENGTH, QUESTION_MAX_LENGTH)
                    : messages.common.charactersUsed(length, QUESTION_MAX_LENGTH)}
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
                      {messages.common.cancel}
                    </Button>
                  )}
                  {/* aria-disabled, not disabled: the button keeps keyboard focus while the request runs. */}
                  <Button ref={askButtonRef} type="submit" aria-disabled={isLoading}>
                    {isLoading ? (
                      <LoaderCircle aria-hidden="true" className="size-4 motion-safe:animate-spin" />
                    ) : (
                      <Send aria-hidden="true" className="size-4" />
                    )}
                    {isLoading ? t.submitting : t.submit}
                  </Button>
                </div>
              </div>
              {inputError && (
                <p id={inputErrorId} role="alert" className="mt-3 text-sm font-medium text-red-700">
                  {inputError === 'empty' ? t.emptyError : t.tooLongError(QUESTION_MAX_LENGTH)}
                </p>
              )}
            </form>
          </Card>

          <Card aria-labelledby="answer-heading">
            <h2 id="answer-heading" className="flex items-center gap-2 text-base font-semibold text-slate-900">
              <MessageSquareText aria-hidden="true" className="size-5 text-brand-700" />
              {t.answerHeading}
            </h2>
            <div className="mt-4">
              <AnswerPanel state={state} />
            </div>
          </Card>
        </div>

        <aside className="space-y-6">
          <Notice tone="warning" title={messages.emergency.title} announce={false}>
            {messages.emergency.body}
          </Notice>

          <TranslationNotice answers />

          <TopicPicker onPick={fillExampleQuestion} busy={isLoading} />
        </aside>
      </div>

      <section aria-labelledby="how-heading" className="mt-10">
        <h2 id="how-heading" className="flex items-center gap-2 text-lg font-semibold text-slate-900">
          <BookOpenCheck aria-hidden="true" className="size-5 text-brand-700" />
          {t.howHeading}
        </h2>
        <ol role="list" className="mt-4 grid gap-4 md:grid-cols-3">
          {[
            { title: t.step1Title, body: [t.step1Body] },
            { title: t.step2Title, body: [t.how1] },
            { title: t.step3Title, body: [t.how2, t.how3] },
          ].map((step, index) => (
            <li key={index} className="rounded-card border border-slate-200/80 bg-white p-5 shadow-card">
              {/* The list already says the order; the number is visual only. */}
              <span
                aria-hidden="true"
                className="flex size-8 items-center justify-center rounded-full bg-navy-950 text-sm font-bold text-cyan-300"
              >
                {index + 1}
              </span>
              <h3 className="mt-3 text-base font-semibold text-slate-900">{step.title}</h3>
              {step.body.map((text) => (
                <p key={text} className="mt-1.5 text-sm text-slate-600">
                  {text}
                </p>
              ))}
            </li>
          ))}
        </ol>
        <p className="mt-4 text-sm text-slate-600">{t.how4}</p>
      </section>
    </>
  )
}
