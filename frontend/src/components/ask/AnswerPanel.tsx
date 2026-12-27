import { useId } from 'react'
import { LoaderCircle, MessageSquareText, ShieldAlert } from 'lucide-react'

import type { AnswerLanguage, AskResponse, AskStatus, CitationStatus } from '../../api/types'
import type { AskState } from '../../hooks/useAskQuestion'
import type { Language } from '../../i18n/languages'
import type { Messages } from '../../i18n/messages'
import { en } from '../../i18n/messages/en'
import { localizeApiError, localizeStatusMessage } from '../../i18n/serverText'
import { useI18n } from '../../i18n/useI18n'
import { answerTextLanguage, displayableResponse, languageNotices, textLanguage } from '../../lib/answerLanguage'
import { linkableSourceIds, unmatchedCitations, usableSources, usesInternationalSource } from '../../lib/sources'
import { Notice } from '../ui/Notice'
import { FormattedAnswer } from './FormattedAnswer'
import { CitationLink, SourceList } from './SourceList'

type NotAnsweredStatus = Exclude<AskStatus, 'answered'>

/**
 * Tones for the statuses where no answer was given. Their headings come from
 * the dictionary; the text under them is the backend's fixed message
 * (`response.answer`), shown unchanged in English and translated otherwise.
 */
const NOT_ANSWERED_TONES: Record<NotAnsweredStatus, 'info' | 'warning'> = {
  no_documents: 'warning',
  no_relevant_evidence: 'info',
  evidence_too_large: 'info',
  insufficient_evidence: 'warning',
}

function notAnsweredInfo(status: AskStatus, messages: Messages) {
  // Own keys only: a status such as "constructor" must not match Object.prototype.
  // An unknown status (the backend added one this version does not know) gets a general heading.
  if (!Object.hasOwn(NOT_ANSWERED_TONES, status)) return { title: messages.answer.statusTitles.unknown, tone: 'info' as const }
  const known = status as NotAnsweredStatus
  return { title: messages.answer.statusTitles[known], tone: NOT_ANSWERED_TONES[known] }
}

const CITATION_STATUSES: readonly CitationStatus[] = ['valid', 'partially_valid', 'invalid', 'missing']

/** The citation status if it is one the backend defines, otherwise null. */
function knownCitationStatus(response: AskResponse): CitationStatus | null {
  return CITATION_STATUSES.includes(response.citation_status as CitationStatus) ? response.citation_status : null
}

/**
 * A caution for answers whose [n] citations could not all be matched to the
 * passages sent to the AI (backend citation_service). "valid" needs none.
 */
function citationCaution(response: AskResponse, messages: Messages): string | undefined {
  const status = knownCitationStatus(response)
  // Missing or unrecognised: the answer was not shown to be checked, so say so.
  if (status === null) return messages.answer.cautions.unavailable
  return status === 'valid' ? undefined : messages.answer.cautions[status]
}

/** Short text for the live region: what changed, not the whole answer. */
function announcementFor(state: AskState, language: Language, messages: Messages): string {
  const announce = messages.answer.announce
  switch (state.phase) {
    case 'idle':
    case 'error': // the error notice is announced as an alert
      return ''
    case 'loading':
      return announce.loading
    case 'cancelled':
      return announce.cancelled
    case 'success': {
      const response = shownResponse(state.response)
      if (response.status === 'answered') {
        return citationCaution(response, messages) ? announce.readyWithCaution : announce.ready
      }
      return announce.notAnswered(
        notAnsweredInfo(response.status, messages).title,
        localizeStatusMessage(response.status, response.answer, language, messages),
      )
    }
  }
}

/** The response as shown: a bare NOT_FOUND sentinel is shown as "insufficient_evidence", never as an answer. */
function shownResponse(response: AskResponse): AskResponse {
  return displayableResponse(response, en.answer.statusMessages.insufficient_evidence)
}

/**
 * Notices about the language of the answer and of the document search. Each
 * appears only when it applies, so an ordinary answer shows none.
 */
function LanguageNotices({ question, response, requested }: { question: string; response: AskResponse; requested?: AnswerLanguage }) {
  const { language, messages } = useI18n()
  const t = messages.answerLanguage
  const notices = languageNotices(question, response, requested, language)

  return (
    <>
      {notices.requestedIn && (
        <Notice tone="info" announce={false}>
          {t.requestedIn(t.names[notices.requestedIn], t.names[language])}
        </Notice>
      )}
      {notices.englishAnswer && requested && (
        <Notice tone="info" title={t.englishAnswerTitle} announce={false}>
          {t.englishAnswerBody(t.names[requested])}
        </Notice>
      )}
      {notices.searchedWithOriginal && (
        <Notice tone="info" title={t.searchedWithOriginalTitle} announce={false}>
          {t.searchedWithOriginalBody}
        </Notice>
      )}
    </>
  )
}

function AskedQuestion({ question }: { question: string }) {
  const { messages } = useI18n()
  return (
    <div className="rounded-lg bg-sunken px-4 py-3">
      <p className="text-sm font-medium text-soft">{messages.answer.yourQuestion}</p>
      {/* The user's own words, marked with their language so screen readers pronounce them correctly. */}
      <p lang={textLanguage(question) ?? undefined} className="mt-1 whitespace-pre-wrap break-words text-sm text-ink">
        {question}
      </p>
    </div>
  )
}

function AnsweredResult({ question, response, requested }: { question: string; response: AskResponse; requested?: AnswerLanguage }) {
  const { language, messages } = useI18n()
  const caution = citationCaution(response, messages)
  // Element IDs must be unique on the page and usable in a URL fragment.
  const idPrefix = `answer-${useId().replace(/[^A-Za-z0-9_-]/g, '')}`
  const cardId = (sourceId: number) => `${idPrefix}-source-${sourceId}`
  const { sources, skipped } = usableSources(response.sources)
  const linkable = linkableSourceIds(response, sources)
  const sourcesById = new Map(sources.map((source) => [source.sourceId, source]))

  return (
    <article aria-labelledby="ai-answer-heading" className="space-y-5">
      <AskedQuestion question={question} />

      <LanguageNotices question={question} response={response} requested={requested} />

      <div>
        <h3
          id="ai-answer-heading"
          className="text-lg font-semibold text-ink"
        >
          {messages.answer.aiHeading}
        </h3>
        {sources.length > 0 && <p className="mt-1 mb-4 text-sm text-soft">{messages.answer.intro}</p>}
        {/* lang: the answer's own language (from its text), which can differ from the interface. */}
        <div data-testid="answer-text" lang={answerTextLanguage(response) ?? undefined} className="mt-3">
          <FormattedAnswer
            text={response.answer}
            citations={{
              linkable,
              render: (sourceId, text, key) => {
                const source = sourcesById.get(sourceId)
                // The link's accessible name is interface text, so it keeps the interface language.
                return source ? (
                  <span key={key} lang={language}>
                    <CitationLink source={source} text={text} cardId={cardId(sourceId)} />
                  </span>
                ) : (
                  text
                )
              },
            }}
          />
        </div>
      </div>

      {caution && (
        <Notice tone="warning" title={messages.answer.cautionTitle} announce={false}>
          {caution}
        </Notice>
      )}

      <section aria-labelledby={`${idPrefix}-safety-heading`} className="flex gap-3 rounded-lg border border-warn-line bg-warn-soft p-4 text-sm text-warn-ink">
        <ShieldAlert aria-hidden="true" className="mt-0.5 size-5 shrink-0" />
        <div className="space-y-1">
          <h3 id={`${idPrefix}-safety-heading`} className="font-semibold">
            {messages.answer.safetyHeading}
          </h3>
          <p>{messages.answer.disclaimer}</p>
          {language !== 'en' && <p>{messages.translationNotice.answers}</p>}
        </div>
      </section>

      {usesInternationalSource(sources) && (
        <Notice tone="info" title={messages.sources.internationalTitle} announce={false}>
          {messages.sources.internationalBody}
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

    </article>
  )
}

function NotAnsweredResult({ question, response, requested }: { question: string; response: AskResponse; requested?: AnswerLanguage }) {
  const { language, messages } = useI18n()
  const { title, tone } = notAnsweredInfo(response.status, messages)

  return (
    <div className="space-y-4">
      <AskedQuestion question={question} />
      <Notice tone={tone} title={title} announce={false}>
        <p>{localizeStatusMessage(response.status, response.answer, language, messages)}</p>
        <p className="mt-2 font-medium">{messages.answer.notAnswered}</p>
      </Notice>
      {/* Only the search notice can apply: the fixed message is shown in the interface language. */}
      <LanguageNotices question={question} response={response} requested={requested} />
      <p className="text-sm text-soft">{messages.answer.urgentInformation}</p>
    </div>
  )
}

function PanelContent({ state }: { state: AskState }) {
  const { language, messages } = useI18n()
  const t = messages.answer
  switch (state.phase) {
    case 'idle':
      return (
        <div className="flex flex-col items-center gap-2 rounded-lg border border-dashed border-field bg-sunken px-4 py-10 text-center text-sm text-soft">
          <MessageSquareText aria-hidden="true" className="size-6 text-faint" />
          <p>{t.idle}</p>
        </div>
      )

    case 'loading':
      return (
        <div className="space-y-3 rounded-lg border border-accent-line bg-accent-soft p-4 text-sm text-accent-ink">
          <p className="flex items-center gap-2 font-semibold">
            <LoaderCircle aria-hidden="true" className="size-5 shrink-0 motion-safe:animate-spin" />
            {t.loadingTitle}
          </p>
          <p>{t.loadingBody}</p>
          <div aria-hidden="true" className="space-y-2 pt-1 motion-safe:animate-pulse">
            <div className="h-2.5 w-11/12 rounded-full bg-accent-line" />
            <div className="h-2.5 w-4/5 rounded-full bg-accent-line" />
            <div className="h-2.5 w-2/3 rounded-full bg-accent-line" />
          </div>
        </div>
      )

    case 'cancelled':
      return (
        <Notice tone="info" title={t.cancelledTitle} announce={false}>
          {t.cancelledBody}
        </Notice>
      )

    case 'error':
      return (
        <Notice tone="error" title={t.errorTitle}>
          <p>{localizeApiError(state.error, language, messages)}</p>
          <p className="mt-1">{t.errorKept}</p>
        </Notice>
      )

    case 'success': {
      const response = shownResponse(state.response)
      return response.status === 'answered' ? (
        <AnsweredResult question={state.question} response={response} requested={state.language} />
      ) : (
        <NotAnsweredResult question={state.question} response={response} requested={state.language} />
      )
    }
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
  const { language, messages } = useI18n()
  return (
    <>
      <p role="status" aria-atomic="true" className="sr-only" data-testid="answer-announcer">
        {announcementFor(state, language, messages)}
      </p>
      <PanelContent state={state} />
    </>
  )
}
