import { describe, expect, it } from 'vitest'

import type { AskResponse } from '../api/types'
import {
  answerTextLanguage,
  displayableResponse,
  isNotFoundSentinel,
  languageNotices,
  reportedAnswerLanguage,
  reportedQueryTranslated,
  textLanguage,
} from './answerLanguage'

/**
 * The same cases as backend rag_service.is_not_found_answer; the expected
 * results were checked against the backend function itself (see the M4 report).
 */
const NOT_FOUND_CASES: [string, boolean][] = [
  ['NOT_FOUND', true],
  ['  NOT_FOUND  ', true],
  ['NOT_FOUND.', true],
  ['NOT_FOUND...', true],
  ['**NOT_FOUND**', true],
  ['**NOT_FOUND**.', true],
  ['`NOT_FOUND`', true],
  ['*`NOT_FOUND`*.', true],
  ['\nNOT_FOUND\n', true],
  ['not_found', false],
  ['NOT FOUND', false],
  ['NOT_FOUND because nothing matched', false],
  ['The documents say NOT_FOUND.', false],
  ['හමු නොවීය', false],
  ['', false],
]

function response(overrides: Partial<AskResponse> = {}): AskResponse {
  return {
    answer: 'Move to higher ground [1].',
    status: 'answered',
    sources: [{ source_id: 1, filename: 'guide.pdf', page_number: 1, document_id: 'd', cited: true }],
    source_ids: [1],
    model: 'm',
    citation_status: 'valid',
    cited_source_ids: [1],
    invalid_citations: [],
    ...overrides,
  }
}

const SI_QUESTION = 'ගංවතුරකදී මා කළ යුත්තේ කුමක්ද?'
const TA_QUESTION = 'வெள்ளத்தின் போது நான் என்ன செய்ய வேண்டும்?'

describe('isNotFoundSentinel (mirrors the backend rule)', () => {
  it.each(NOT_FOUND_CASES)('%j → %s', (text, expected) => {
    expect(isNotFoundSentinel(text)).toBe(expected)
  })

  it.each([null, undefined, 42, {}])('a non-string answer (%j) is not the sentinel', (value) => {
    expect(isNotFoundSentinel(value)).toBe(false)
  })
})

describe('response metadata is validated', () => {
  it.each([
    ['en', 'en'], ['si', 'si'], ['ta', 'ta'],
    ['fr', null], ['SI', null], ['', null], [null, null], [undefined, null], [1, null], [['si'], null],
  ])('answer_language %j → %j', (value, expected) => {
    expect(reportedAnswerLanguage({ answer_language: value as AskResponse['answer_language'] })).toBe(expected)
  })

  it.each([
    [true, true], [false, false], ['false', null], [0, null], [null, null], [undefined, null],
  ])('query_translated %j → %j', (value, expected) => {
    expect(reportedQueryTranslated({ query_translated: value as boolean })).toBe(expected)
  })
})

describe('textLanguage', () => {
  it.each([
    ['Move to higher ground [1].', 'en'],
    ['උස් ස්ථානයකට යන්න [1].', 'si'],
    ['உயரமான இடத்துக்குச் செல்லுங்கள் [1].', 'ta'],
    ['ගංවතුර (flood) සඳහා [1]', 'si'], // Sinhala with an English term in brackets is still Sinhala
    ['[1] [2] 2024', null],
    ['', null],
  ])('%j → %j', (text, expected) => {
    expect(textLanguage(text)).toBe(expected)
  })

  it('uses the text, not the backend report, when the text has letters', () => {
    expect(answerTextLanguage({ answer: 'In English [1].', answer_language: 'si' })).toBe('en')
    expect(answerTextLanguage({ answer: '[1]', answer_language: 'ta' })).toBe('ta')
    expect(answerTextLanguage({ answer: '[1]', answer_language: 'xx' as never })).toBeNull()
  })
})

describe('languageNotices', () => {
  const none = { englishAnswer: false, searchedWithOriginal: false, requestedIn: null }

  it('shows nothing for an ordinary answer in the requested language', () => {
    expect(languageNotices('What now?', response({ answer_language: 'en', query_translated: false }), 'en', 'en')).toEqual(none)
    expect(languageNotices(SI_QUESTION, response({ answer: 'උස් තැනකට යන්න [1].', answer_language: 'si', query_translated: true }), 'si', 'si')).toEqual(none)
    expect(languageNotices(TA_QUESTION, response({ answer: 'உயரமான இடம் [1].', answer_language: 'ta', query_translated: true }), 'ta', 'ta')).toEqual(none)
  })

  it.each(['si', 'ta'] as const)('notes an English answer when %s was requested', (code) => {
    const notices = languageNotices('Flood?', response({ answer_language: code }), code, code)
    expect(notices.englishAnswer).toBe(true)
  })

  it('notes the original-question search only when the question needed translating and was not translated', () => {
    expect(languageNotices(SI_QUESTION, response({ answer: 'උස් [1]', query_translated: false }), 'si', 'si').searchedWithOriginal).toBe(true)
    expect(languageNotices(TA_QUESTION, response({ answer: 'உயர் [1]', query_translated: false }), 'en', 'en').searchedWithOriginal).toBe(true)
    // An English question needs no translation, whatever language is selected.
    expect(languageNotices('Flood?', response({ query_translated: false }), 'si', 'si').searchedWithOriginal).toBe(false)
    // Missing or malformed metadata says nothing.
    expect(languageNotices(SI_QUESTION, response({ answer: 'උස් [1]', query_translated: undefined }), 'si', 'si').searchedWithOriginal).toBe(false)
    expect(languageNotices(SI_QUESTION, response({ answer: 'උස් [1]', query_translated: 'no' as never }), 'si', 'si').searchedWithOriginal).toBe(false)
  })

  it('applies the search notice to fixed messages too, but never the English-answer notice', () => {
    const fixed = response({ status: 'no_relevant_evidence', answer: 'No relevant information was found in the available documents.', answer_language: 'en', query_translated: false })
    expect(languageNotices(SI_QUESTION, fixed, 'si', 'si')).toEqual({ ...none, searchedWithOriginal: true })
  })

  it('shows no search notice when there are no documents at all', () => {
    const empty = response({ status: 'no_documents', answer: 'No documents are available in the knowledge base yet.', answer_language: 'en', query_translated: false })
    expect(languageNotices(SI_QUESTION, empty, 'si', 'si')).toEqual(none)
  })

  it('notes an answer requested in another language than the one now selected', () => {
    expect(languageNotices(SI_QUESTION, response({ answer: 'උස් [1]', query_translated: true }), 'si', 'ta').requestedIn).toBe('si')
  })

  it('shows nothing for a request sent without a language (older requests)', () => {
    expect(languageNotices(SI_QUESTION, response({ query_translated: false }), undefined, 'si')).toEqual(none)
  })
})

describe('displayableResponse', () => {
  const MESSAGE = 'The available documents do not contain enough information to answer this question reliably.'

  it('turns a bare NOT_FOUND answer into insufficient evidence, with no sources or citations', () => {
    const shown = displayableResponse(response({ answer: '**NOT_FOUND**.', answer_language: 'si' }), MESSAGE)
    expect(shown).toMatchObject({
      status: 'insufficient_evidence', answer: MESSAGE, sources: [], cited_source_ids: [], citation_status: null, answer_language: 'en',
    })
  })

  it('leaves every other response untouched', () => {
    const answered = response()
    const fixed = response({ status: 'insufficient_evidence', answer: MESSAGE })
    expect(displayableResponse(answered, MESSAGE)).toBe(answered)
    expect(displayableResponse(fixed, MESSAGE)).toBe(fixed)
    const mention = response({ answer: 'The documents say NOT_FOUND.' })
    expect(displayableResponse(mention, MESSAGE)).toBe(mention)
  })
})
