import { useId, useLayoutEffect, useRef, useState, type FormEvent } from 'react'
import { LoaderCircle, Send, X } from 'lucide-react'

import { QUESTION_MAX_LENGTH } from '../api/types'
import { AnswerPanel } from '../components/ask/AnswerPanel'
import { PrivacyNotice } from '../components/ask/PrivacyNotice'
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
import type { TopicKey } from '../lib/topics'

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
 * after a failure or a cancellation. Text the user typed or edited never
 * changes with the language; an example that was only picked does.
 * `initialTopic`: a topic chosen on another page; its example starts in the box.
 */
export function AskPage({ initialTopic = null }: { initialTopic?: TopicKey | null }) {
  const [typedQuestion, setTypedQuestion] = useState('')
  // The picked example, until the user edits it: kept as a topic, so it follows a language change.
  const [exampleTopic, setExampleTopic] = useState<TopicKey | null>(initialTopic)
  const [inputError, setInputError] = useState<InputError | null>(null)
  const { state, ask, cancel, isLoading } = useAskQuestion()
  const { language, messages } = useI18n()
  const t = messages.ask
  const question = exampleTopic ? messages.topics[exampleTopic].question : typedQuestion
  const questionId = useId()
  const hintId = useId()
  const countId = useId()
  const inputErrorId = useId()
  const privacyId = useId()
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
  function fillExampleQuestion(topic: TopicKey) {
    if (isLoading) return
    setExampleTopic(topic)
    setInputError(null)
    questionRef.current?.focus()
  }

  // When the request ends (answer, error or cancel) the Cancel button goes
  // away. If it had focus and focus has now fallen back to the page, put it on
  // Ask instead of losing it. Focus is never taken from anywhere else (such as
  // the question box), so typing is not interrupted. A layout effect: focus is
  // back before the change is shown, so it is never missing in between.
  useLayoutEffect(() => {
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

      <div className="grid grid-cols-[minmax(0,1fr)] gap-6 xl:grid-cols-[minmax(0,1fr)_20rem]">
        <div className="space-y-6">
          <Card aria-labelledby={`${questionId}-label`} className="border-field shadow-raised">
            <form noValidate onSubmit={handleSubmit}>
              <label id={`${questionId}-label`} htmlFor={questionId} className="block text-lg font-semibold text-ink">
                {t.questionLabel}
              </label>
              <p id={hintId} className="mt-1 text-sm text-soft">
                {t.questionHint}
              </p>

              <textarea
                ref={questionRef}
                id={questionId}
                value={question}
                onChange={(event) => {
                  setTypedQuestion(event.target.value)
                  setExampleTopic(null)
                  setInputError(null)
                }}
                readOnly={isLoading}
                rows={5}
                aria-describedby={[hintId, privacyId, countId, inputError && inputErrorId].filter(Boolean).join(' ')}
                aria-invalid={tooLong || inputError !== null}
                className={cn(
                  // scroll-mt: when a topic puts focus here, the box is not hidden under the sticky header.
                  'mt-3 block w-full scroll-mt-28 resize-y rounded-lg border bg-surface px-4 py-3 text-lg leading-relaxed text-ink',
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
                  ? messages.common.charactersOver(length - QUESTION_MAX_LENGTH, QUESTION_MAX_LENGTH)
                  : messages.common.charactersUsed(length, QUESTION_MAX_LENGTH)}
              </p>

              {/* Between the question and the Ask button, so it is seen before anything is sent. */}
              <PrivacyNotice doNotShareId={privacyId} className="mt-4" />

              <div className="mt-4 flex flex-wrap items-center justify-end gap-3">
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
                <p id={inputErrorId} role="alert" className="mt-3 text-sm font-medium text-danger">
                  {inputError === 'empty' ? t.emptyError : t.tooLongError(QUESTION_MAX_LENGTH)}
                </p>
              )}
            </form>
          </Card>

          <Card aria-labelledby="answer-heading">
            <h2 id="answer-heading" className="text-lg font-semibold text-ink">
              {t.answerHeading}
            </h2>
            <div className="mt-4">
              <AnswerPanel state={state} />
            </div>
          </Card>
        </div>

        <aside className="space-y-6">
          <Notice tone="emergency" title={messages.emergency.title} announce={false}>
            {messages.emergency.body}
          </Notice>

          <TranslationNotice answers />

          <TopicPicker onPick={fillExampleQuestion} busy={isLoading} />
        </aside>
      </div>

      <section aria-labelledby="how-heading" className="mt-10 border-t border-line pt-8">
        <h2 id="how-heading" className="text-lg font-semibold text-ink">
          {t.howHeading}
        </h2>
        <ol role="list" className="mt-4 grid gap-6 md:grid-cols-3">
          {[
            { title: t.step1Title, body: [t.step1Body] },
            { title: t.step2Title, body: [t.how1] },
            { title: t.step3Title, body: [t.how2, t.how3] },
          ].map((step, index) => (
            <li key={index}>
              {/* The list already says the order; the number is visual only. */}
              <span
                aria-hidden="true"
                className="flex size-8 items-center justify-center rounded-full bg-accent-soft text-sm font-semibold text-accent-ink"
              >
                {index + 1}
              </span>
              <h3 className="mt-3 text-base font-semibold text-ink">{step.title}</h3>
              {step.body.map((text) => (
                <p key={text} className="mt-1.5 text-sm text-soft">
                  {text}
                </p>
              ))}
            </li>
          ))}
        </ol>
        <p className="mt-4 text-sm text-soft">{t.how4}</p>
      </section>
    </>
  )
}
