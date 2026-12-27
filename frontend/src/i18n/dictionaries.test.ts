import { describe, expect, it } from 'vitest'

import { ApiError, toApiError } from '../api/errors'
import { QUESTION_MAX_LENGTH, SEARCH_QUERY_MAX_LENGTH } from '../api/types'
import { QUESTION_TOO_LONG_MESSAGE } from '../pages/AskPage'
import { QUERY_TOO_LONG_MESSAGE } from '../pages/SearchPage'
import { LANGUAGES, type Language } from './languages'
import type { Messages } from './messages'
import { en } from './messages/en'
import { si } from './messages/si'
import { ta } from './messages/ta'
import { localizeApiError, localizeServerDetail, localizeStatusMessage } from './serverText'

const DICTIONARIES: Record<Language, Messages> = { en, si, ta }
const SCRIPT: Record<'si' | 'ta', RegExp> = { si: /[\u0D80-\u0DFF]/, ta: /[\u0B80-\u0BFF]/ }

type Leaf = { path: string; value: unknown }

function leaves(value: unknown, prefix = ''): Leaf[] {
  if (typeof value === 'object' && value !== null) {
    return Object.entries(value).flatMap(([key, child]) => leaves(child, prefix ? `${prefix}.${key}` : key))
  }
  return [{ path: prefix, value }]
}

function at(dictionary: Messages, path: string): unknown {
  return path.split('.').reduce<unknown>((node, key) => (node as Record<string, unknown>)[key], dictionary)
}

/**
 * Sample arguments for every function in the dictionaries, and the values the
 * result must contain (numbers, file names and queries must survive translation).
 */
const FUNCTION_SAMPLES: Record<string, { args: unknown[]; contains: string[] }> = {
  'common.pageTitle': { args: ['PAGE'], contains: ['PAGE', 'SafeLanka AI'] },
  'common.charactersUsed': { args: [12, 1000], contains: ['12', '1000'] },
  'common.charactersOver': { args: [7, 1000], contains: ['7', '1000'] },
  'ask.tooLongError': { args: [1000], contains: ['1000'] },
  'answerLanguage.englishAnswerBody': { args: ['LANG'], contains: ['LANG'] },
  'answerLanguage.requestedIn': { args: ['FIRST', 'SECOND'], contains: ['FIRST', 'SECOND'] },
  'answer.announce.notAnswered': { args: ['TITLE', 'MESSAGE'], contains: ['TITLE', 'MESSAGE'] },
  'sources.headingWithCount': { args: [4], contains: ['4'] },
  'sources.andMore': { args: [6], contains: ['6'] },
  'sources.sourceName': { args: [3, 'flood_guide.pdf'], contains: ['3', 'flood_guide.pdf'] },
  'sources.sourceNameWithPage': { args: [3, 'flood_guide.pdf', 12], contains: ['3', 'flood_guide.pdf', '12'] },
  'sources.page': { args: [12], contains: ['12'] },
  'sources.skipped': { args: [2], contains: ['2'] },
  'search.tooLongError': { args: [1000], contains: ['1000'] },
  'searchResults.passages': { args: [3], contains: ['3'] },
  'searchResults.summaryBeforeCount': { args: ['QUERY'], contains: [] },
  'searchResults.summaryAfterCount': { args: ['QUERY'], contains: [] },
  'searchResults.skipped': { args: [2], contains: ['2'] },
  'searchResults.resultName': { args: [5, 'flood_guide.pdf'], contains: ['5', 'flood_guide.pdf'] },
  'searchResults.page': { args: [12], contains: ['12'] },
  'searchResults.toggleName': { args: [false, 5], contains: ['5'] },
  'searchResults.announce.found': { args: [3], contains: ['3'] },
  'documents.rule1': { args: [300], contains: ['300', '15 MB'] },
  'documents.selected': { args: ['guide.pdf', '2 MB'], contains: ['guide.pdf', '2 MB'] },
  'uploadValidation.overLimit': { args: ['20 MB'], contains: ['20 MB', '15 MB'] },
  'library.pages': { args: [7], contains: ['7'] },
  'guide.pages': { args: [2, 3], contains: ['2', '3'] },
  'uploadValidation.bytes': { args: [9], contains: ['9'] },
  'uploadStatus.uploading': { args: ['guide.pdf'], contains: ['guide.pdf'] },
  'uploadStatus.percentSent': { args: [40], contains: ['40%'] },
  'uploadStatus.announce.uploading': { args: ['guide.pdf'], contains: ['guide.pdf'] },
  'uploadStatus.announce.success': { args: ['PAGES', 'SECTIONS'], contains: ['PAGES', 'SECTIONS'] },
  'uploadStatus.announce.pages': { args: [2, '2'], contains: ['2'] },
  'uploadStatus.announce.sections': { args: [8, '8'], contains: ['8'] },
  'serverMessages.tooManyPages': { args: [300], contains: ['300'] },
}

describe('dictionaries', () => {
  const english = leaves(en)

  it.each(['si', 'ta'] as const)('%s has exactly the English keys, with the same kind of value', (code) => {
    const translated = leaves(DICTIONARIES[code])

    expect(translated.map((leaf) => leaf.path)).toEqual(english.map((leaf) => leaf.path))
    for (const { path, value } of english) {
      const other = at(DICTIONARIES[code], path)
      expect(typeof other, path).toBe(typeof value)
      if (typeof value === 'function') expect((other as () => unknown).length, path).toBe(value.length)
    }
  })

  it.each(LANGUAGES.map(({ code }) => code))('%s has no empty text', (code) => {
    for (const { path, value } of leaves(DICTIONARIES[code])) {
      if (typeof value === 'string' && path !== 'search.how3AfterLink' && path !== 'uploadStatus.nextAfter') {
        expect(value.trim(), path).not.toBe('')
      }
    }
  })

  it('has a sample for every function, so each one is checked below', () => {
    const functions = english.filter((leaf) => typeof leaf.value === 'function').map((leaf) => leaf.path)
    expect(Object.keys(FUNCTION_SAMPLES).sort()).toEqual(functions.sort())
  })

  it.each(LANGUAGES.map(({ code }) => code))('%s keeps every number, name and query passed to its texts', (code) => {
    for (const [path, { args, contains }] of Object.entries(FUNCTION_SAMPLES)) {
      const text = (at(DICTIONARIES[code], path) as (...values: unknown[]) => string)(...args)
      expect(typeof text, path).toBe('string')
      for (const part of contains) expect(text, path).toContain(part)
    }
  })

  it('puts the search query in each language’s summary sentence exactly once', () => {
    for (const { code } of LANGUAGES) {
      const t = DICTIONARIES[code].searchResults
      const sentence = t.summaryBeforeCount('QUERY') + t.passages(3) + t.summaryAfterCount('QUERY')
      expect(sentence.split('QUERY'), code).toHaveLength(2)
    }
  })

  it.each(['si', 'ta'] as const)('%s text is written in its own script, apart from names and units', (code) => {
    const allowedLatinOnly = new Set(['common.pageTitle', 'search.how3AfterLink', 'uploadStatus.nextAfter'])
    for (const { path, value } of leaves(DICTIONARIES[code])) {
      if (allowedLatinOnly.has(path)) continue
      const text = typeof value === 'function' ? String(FUNCTION_SAMPLES[path] && value(...FUNCTION_SAMPLES[path].args)) : String(value)
      if (path === 'searchResults.summaryAfterCount' || path === 'searchResults.summaryBeforeCount') continue
      expect(text, path).toMatch(SCRIPT[code])
    }
  })

  it('keeps the citation format [1], [2] untranslated in every language', () => {
    for (const { code } of LANGUAGES) {
      expect(DICTIONARIES[code].ask.how2, code).toContain('[1], [2]')
      expect(DICTIONARIES[code].sources.linkHint, code).toContain('[1]')
    }
  })

  it('English constants exported by the pages match the dictionary', () => {
    expect(QUESTION_TOO_LONG_MESSAGE).toBe(en.ask.tooLongError(QUESTION_MAX_LENGTH))
    expect(QUERY_TOO_LONG_MESSAGE).toBe(en.search.tooLongError(SEARCH_QUERY_MAX_LENGTH))
  })
})

describe('search placeholder', () => {
  // The search box is one line and about 188px wide on a 320px phone, so longer text is cut off.
  it.each([['en', en], ['si', si], ['ta', ta]] as const)('%s is short enough for a narrow phone', (_language, messages) => {
    const characters = [...new Intl.Segmenter().segment(messages.search.placeholder)].length
    expect(characters).toBeGreaterThan(0)
    expect(characters).toBeLessThanOrEqual(12)
  })
})

describe('disaster-safety wording', () => {
  // The official names, used wherever English names the Disaster Management Centre.
  const DMC = { en: 'Disaster Management Centre', si: 'ආපදා කළමනාකරණ මධ්‍යස්ථාන', ta: 'அனர்த்த முகாமைத்துவ நிலைய' } as const
  const MENTIONS_DMC = ['footer.followOfficial', 'emergency.body', 'answer.disclaimer', 'answer.urgentInformation']

  it.each(LANGUAGES.map(({ code }) => code))('%s names the Disaster Management Centre in every emergency instruction', (code) => {
    for (const path of MENTIONS_DMC) {
      expect(at(DICTIONARIES[code], path), path).toEqual(expect.stringContaining(DMC[code]))
    }
  })

  it.each(['si', 'ta'] as const)('%s says the AI answer is not an official warning, and the page that it is unreviewed', (code) => {
    const t = DICTIONARIES[code]
    // The English source of each sentence states a negation; the translations must too.
    expect(t.answer.disclaimer).toMatch(code === 'si' ? /නොවේ/ : /அல்ல/)
    expect(t.translationNotice.interface).toMatch(code === 'si' ? /සමාලෝචනය කර නැත/ : /சரிபார்க்கப்படவில்லை/)
    expect(t.translationNotice.answers).toMatch(code === 'si' ? /ඉංග්‍රීසි/ : /ஆங்கில/)
    expect(t.translationNotice.answers).toMatch(code === 'si' ? /සමාලෝචනය කර නැත/ : /சரிபார்க்கப்படவில்லை/)
  })
})

describe('server text in the selected language', () => {
  const QA_TEXT = en.answer.statusMessages.insufficient_evidence

  it('shows the backend status message unchanged in English', () => {
    expect(localizeStatusMessage('insufficient_evidence', QA_TEXT, 'en', en)).toBe(QA_TEXT)
  })

  it.each(['si', 'ta'] as const)('translates a known backend status message into %s', (code) => {
    expect(localizeStatusMessage('insufficient_evidence', QA_TEXT, code, DICTIONARIES[code])).toBe(
      DICTIONARIES[code].answer.statusMessages.insufficient_evidence,
    )
  })

  it('never replaces a changed or unknown backend message with a translation', () => {
    expect(localizeStatusMessage('insufficient_evidence', 'A new server wording.', 'si', si)).toBe('A new server wording.')
    expect(localizeStatusMessage('answered', 'Answer text.', 'ta', ta)).toBe('Answer text.')
  })

  it.each([
    ['Only PDF files are supported.', 'onlyPdf'],
    ['Duplicate document: this PDF has already been uploaded.', 'duplicate'],
    ['No selectable text was found. This may be a scanned PDF. OCR support will be added later.', 'noSelectableText'],
  ] as const)('translates the backend upload error %j', (detail, key) => {
    expect(localizeServerDetail(detail, si)).toBe(si.serverMessages[key])
    expect(localizeServerDetail(detail, ta)).toBe(ta.serverMessages[key])
  })

  it('translates the page-limit error with its number', () => {
    expect(localizeServerDetail('PDF exceeds the maximum of 300 pages.', ta)).toBe(ta.serverMessages.tooManyPages(300))
    expect(localizeServerDetail('Something else.', ta)).toBeNull()
  })

  const axiosError = (status: number, detail: unknown) =>
    Object.assign(new Error('x'), { isAxiosError: true, response: { status, data: { detail } } })

  it.each([
    [axiosError(503, 'GEMINI_API_KEY is not set'), 'ai', 'aiUnavailable'],
    [axiosError(502, 'proxy'), 'ai', 'aiFailed'],
    [axiosError(504, 'proxy'), 'ai', 'aiTimeout'],
    [axiosError(503, 'x'), 'knowledge-base', 'knowledgeBaseUnavailable'],
    [axiosError(429, 'slow down'), 'ai', 'rateLimited'],
    [axiosError(500, 'trace'), 'ai', 'serverError'],
    [axiosError(422, [{ loc: ['body'], msg: 'bad', type: 'x', input: 'secret' }]), 'ai', 'validation'],
    [Object.assign(new Error('x'), { isAxiosError: true, code: 'ECONNABORTED' }), 'ai', 'timeout'],
    [Object.assign(new Error('x'), { isAxiosError: true }), 'ai', 'network'],
    [new Error('bug'), 'ai', 'unexpected'],
  ] as const)('maps error %# to a fixed message in every language', (error, service, code) => {
    const apiError = toApiError(error, service)
    expect(apiError.code).toBe(code)
    expect(apiError.message).toBe(en.errors[code]) // English unchanged
    expect(localizeApiError(apiError, 'en', en)).toBe(en.errors[code])
    expect(localizeApiError(apiError, 'si', si)).toBe(si.errors[code])
    expect(localizeApiError(apiError, 'ta', ta)).toBe(ta.errors[code])
  })

  it('shows a backend 4xx detail as sent in English, translated when known, and never raw in Sinhala or Tamil', () => {
    const known = toApiError(axiosError(409, 'Duplicate document: this PDF has already been uploaded.'), 'knowledge-base')
    const unknown = toApiError(axiosError(400, 'Some new server rule.'), 'knowledge-base')

    expect(known.code).toBe('server_detail')
    expect(localizeApiError(known, 'en', en)).toBe('Duplicate document: this PDF has already been uploaded.')
    expect(localizeApiError(known, 'si', si)).toBe(si.serverMessages.duplicate)
    expect(localizeApiError(unknown, 'en', en)).toBe('Some new server rule.')
    expect(localizeApiError(unknown, 'ta', ta)).toBe(ta.errors.requestRejected)
  })

  it('an ApiError made without a code reads as unexpected in other languages', () => {
    expect(localizeApiError(new ApiError('Failed.', 'network'), 'si', si)).toBe(si.errors.unexpected)
    expect(localizeApiError(new ApiError('Failed.', 'network'), 'en', en)).toBe('Failed.')
  })
})
