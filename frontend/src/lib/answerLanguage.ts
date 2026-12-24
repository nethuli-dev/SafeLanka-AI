import type { AnswerLanguage, AskResponse } from '../api/types'

/**
 * Language metadata of an /api/ask response, checked before use.
 *
 * The backend sends `answer_language` (the language it asked Gemini to answer
 * in) and `query_translated` (whether the search used an English translation
 * of the question). Both are optional and come from the network, so anything
 * other than the documented values is treated as missing. `answer_language` is
 * a request, not a check: the text itself decides which language it is in.
 */

const SINHALA = /[\u0D80-\u0DFF]/
const TAMIL = /[\u0B80-\u0BFF]/
const LATIN = /[A-Za-z]/

const ANSWER_LANGUAGES: readonly AnswerLanguage[] = ['en', 'si', 'ta']

export function isAnswerLanguage(value: unknown): value is AnswerLanguage {
  return typeof value === 'string' && (ANSWER_LANGUAGES as readonly string[]).includes(value)
}

/** `answer_language` if it is one the backend defines, otherwise null. */
export function reportedAnswerLanguage(response: Pick<AskResponse, 'answer_language'>): AnswerLanguage | null {
  return isAnswerLanguage(response.answer_language) ? response.answer_language : null
}

/** `query_translated` if it is a boolean, otherwise null (unknown). */
export function reportedQueryTranslated(response: Pick<AskResponse, 'query_translated'>): boolean | null {
  return typeof response.query_translated === 'boolean' ? response.query_translated : null
}

/**
 * The language a text is written in, from its letters: Sinhala or Tamil if it
 * has any of those letters (the one with more wins), English if it has only
 * Latin letters, null if it has none (e.g. only numbers or citations).
 */
export function textLanguage(text: string): AnswerLanguage | null {
  let sinhala = 0
  let tamil = 0
  let latin = false
  for (const character of text) {
    if (SINHALA.test(character)) sinhala += 1
    else if (TAMIL.test(character)) tamil += 1
    else if (LATIN.test(character)) latin = true
  }
  if (sinhala > 0 || tamil > 0) return sinhala >= tamil ? 'si' : 'ta'
  return latin ? 'en' : null
}

/** The language of an answer: from its text when possible, else the backend's report. */
export function answerTextLanguage(response: Pick<AskResponse, 'answer' | 'answer_language'>): AnswerLanguage | null {
  return textLanguage(typeof response.answer === 'string' ? response.answer : '') ?? reportedAnswerLanguage(response)
}

/** Whether the question contains Sinhala or Tamil letters (the backend translates only those). */
export function needsQueryTranslation(question: string): boolean {
  return SINHALA.test(question) || TAMIL.test(question)
}

/**
 * True if the text is only the insufficient-evidence sentinel "NOT_FOUND".
 *
 * Mirrors backend rag_service.is_not_found_answer exactly: surrounding
 * whitespace, Markdown backticks or bold and a trailing period are ignored,
 * in any nesting order. A sentence that mentions NOT_FOUND is not a match.
 */
export function isNotFoundSentinel(text: unknown): boolean {
  let current = typeof text === 'string' ? text.trim() : ''
  let previous: string | null = null
  while (current !== previous) {
    previous = current
    current = current.trim().replace(/^[`*]+|[`*]+$/g, '').replace(/\.+$/, '')
  }
  return current === 'NOT_FOUND'
}

/**
 * The response to display. The backend already turns a NOT_FOUND reply into
 * "insufficient_evidence"; if a bare sentinel ever arrives as an answer, it is
 * shown as that status too, never as answer text.
 */
export function displayableResponse(response: AskResponse, insufficientEvidenceMessage: string): AskResponse {
  if (response.status !== 'answered' || !isNotFoundSentinel(response.answer)) return response
  return {
    ...response,
    status: 'insufficient_evidence',
    answer: insufficientEvidenceMessage,
    sources: [],
    source_ids: [],
    citation_status: null,
    cited_source_ids: [],
    invalid_citations: [],
    answer_language: 'en',
  }
}

export interface LanguageNotices {
  /** A Sinhala or Tamil answer was requested but the answer text is English. */
  englishAnswer: boolean
  /** The question needed translating for the search, and the backend says it was not translated. */
  searchedWithOriginal: boolean
  /** The answer was requested in another language than the one now selected. */
  requestedIn: AnswerLanguage | null
}

/**
 * Which language notices an answered or not-answered result needs. `requested`
 * is the language sent with the question (undefined for older requests, which
 * then get no notices); `current` is the interface language now.
 */
export function languageNotices(
  question: string,
  response: AskResponse,
  requested: AnswerLanguage | undefined,
  current: AnswerLanguage,
): LanguageNotices {
  if (!requested) return { englishAnswer: false, searchedWithOriginal: false, requestedIn: null }
  const answered = response.status === 'answered'
  return {
    englishAnswer: answered && requested !== 'en' && answerTextLanguage(response) === 'en',
    // Strictly false: a missing or malformed value says nothing, so no notice. With no
    // documents there were no results to be less complete, so the notice would only confuse.
    searchedWithOriginal:
      response.status !== 'no_documents' && needsQueryTranslation(question) && reportedQueryTranslated(response) === false,
    requestedIn: answered && requested !== current ? requested : null,
  }
}
