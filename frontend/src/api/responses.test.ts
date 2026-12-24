import { afterEach, describe, expect, it, vi } from 'vitest'

import { askQuestion } from './ask'
import { apiClient } from './client'
import { uploadDocument } from './documents'
import { ApiError } from './errors'
import { INVALID_RESPONSE_MESSAGE, parseAskResponse, parseSearchResponse, parseUploadResponse } from './responses'
import { getHealth } from './health'
import { searchKnowledgeBase } from './search'
import type { AskResponse, DocumentUploadResponse, SearchResponse } from './types'

// HTTP 200 bodies that are empty or of the wrong kind (a proxy page, a truncated reply, a bug).
const NOT_OBJECTS: unknown[] = [undefined, null, '', 'OK', '<html>Bad gateway</html>', 0, 1, true, false, [], [{}]]

const ASK: AskResponse = {
  answer: 'Move to higher ground [1].',
  status: 'answered',
  sources: [{ source_id: 1, filename: 'guide.pdf', page_number: 1, document_id: 'd', cited: true }],
  source_ids: [1],
  model: 'm',
  citation_status: 'valid',
  cited_source_ids: [1],
  invalid_citations: [],
}
const SEARCH: SearchResponse = { query: 'q', top_k: 5, total_results: 0, results: [], message: 'No matching results found.' }
const UPLOAD: DocumentUploadResponse = {
  message: 'ok', document_id: 'd', filename: 'guide.pdf', file_hash: 'h', total_pages: 1, total_chunks: 2, stored_vectors: 2,
}

function expectInvalid(run: () => unknown) {
  let thrown: unknown
  try {
    run()
  } catch (error) {
    thrown = error
  }
  expect(thrown).toBeInstanceOf(ApiError)
  expect(thrown).toMatchObject({ code: 'invalidResponse', kind: 'unknown', status: null, message: INVALID_RESPONSE_MESSAGE })
}

afterEach(() => vi.restoreAllMocks())

describe('parseAskResponse', () => {
  it.each(NOT_OBJECTS)('rejects a body that is not an object: %j', (body) => {
    expectInvalid(() => parseAskResponse(body))
  })

  it.each([
    ['no status', { answer: 'x' }],
    ['empty status', { status: '', answer: 'x' }],
    ['numeric status', { status: 1, answer: 'x' }],
    ['no answer', { status: 'answered' }],
    ['null answer', { status: 'no_documents', answer: null }],
    ['object answer', { status: 'answered', answer: { text: 'x' } }],
    ['empty successful answer', { ...ASK, answer: '' }],
    ['blank successful answer', { ...ASK, answer: '  \n\t ' }],
  ])('rejects %s', (_name, body) => {
    expectInvalid(() => parseAskResponse(body))
  })

  it('returns valid bodies unchanged (the same object)', () => {
    expect(parseAskResponse(ASK)).toBe(ASK)
    const fixed = { ...ASK, status: 'insufficient_evidence', answer: 'The available documents do not contain enough information.' }
    expect(parseAskResponse(fixed)).toBe(fixed)
  })

  it('keeps an unknown status for the page to describe in general terms', () => {
    const future = { ...ASK, status: 'some_future_status', answer: 'A new message.' }
    expect(parseAskResponse(future)).toBe(future)
  })

  it('leaves malformed inner fields to the display checks (they are validated where shown)', () => {
    const odd = { status: 'answered', answer: 'Text [1].', sources: 'x', cited_source_ids: null, invalid_citations: 5 }
    expect(parseAskResponse(odd)).toBe(odd)
  })
})

describe('parseSearchResponse', () => {
  it.each(NOT_OBJECTS)('rejects a body that is not an object: %j', (body) => {
    expectInvalid(() => parseSearchResponse(body))
  })

  it.each([
    ['no results', { query: 'q', message: 'm' }],
    ['null results', { ...SEARCH, results: null }],
    ['results as text', { ...SEARCH, results: 'none' }],
  ])('rejects %s, rather than reporting that nothing matched', (_name, body) => {
    expectInvalid(() => parseSearchResponse(body))
  })

  it('returns valid bodies unchanged', () => {
    expect(parseSearchResponse(SEARCH)).toBe(SEARCH)
  })
})

describe('parseUploadResponse', () => {
  it.each(NOT_OBJECTS)('rejects a body that is not an object: %j', (body) => {
    expectInvalid(() => parseUploadResponse(body))
  })

  it('returns object bodies unchanged, even with fields missing', () => {
    expect(parseUploadResponse(UPLOAD)).toBe(UPLOAD)
    const partial = { message: 'ok' }
    expect(parseUploadResponse(partial)).toBe(partial)
  })
})

describe('the API functions check the body', () => {
  it.each([null, '', 'OK', []])('askQuestion rejects HTTP 200 with %j', async (data) => {
    vi.spyOn(apiClient, 'request').mockResolvedValue({ data })
    await expect(askQuestion({ question: 'Flood?', language: 'en' })).rejects.toMatchObject({ code: 'invalidResponse' })
  })

  it.each([null, '', { results: null }])('searchKnowledgeBase rejects HTTP 200 with %j', async (data) => {
    vi.spyOn(apiClient, 'request').mockResolvedValue({ data })
    await expect(searchKnowledgeBase({ query: 'flood', top_k: 5 })).rejects.toMatchObject({ code: 'invalidResponse' })
  })

  it.each([null, '', 'OK'])('uploadDocument rejects HTTP 200 with %j', async (data) => {
    vi.spyOn(apiClient, 'request').mockResolvedValue({ data })
    const file = new File(['%PDF-1.4'], 'guide.pdf', { type: 'application/pdf' })
    await expect(uploadDocument(file)).rejects.toMatchObject({ code: 'invalidResponse' })
  })

  it('still resolves valid bodies through each function', async () => {
    const request = vi.spyOn(apiClient, 'request')
    request.mockResolvedValueOnce({ data: ASK })
    await expect(askQuestion({ question: 'Flood?' })).resolves.toBe(ASK)
    request.mockResolvedValueOnce({ data: SEARCH })
    await expect(searchKnowledgeBase({ query: 'flood', top_k: 5 })).resolves.toBe(SEARCH)
    request.mockResolvedValueOnce({ data: UPLOAD })
    await expect(uploadDocument(new File(['%PDF'], 'guide.pdf', { type: 'application/pdf' }))).resolves.toBe(UPLOAD)
  })
})

describe('getHealth checks that the reply is this backend', () => {
  it('accepts the backend health reply', async () => {
    vi.spyOn(apiClient, 'request').mockResolvedValue({ data: { status: 'healthy', application: 'SafeLanka AI' } })
    await expect(getHealth()).resolves.toEqual({ status: 'healthy', application: 'SafeLanka AI' })
  })

  // A wrong VITE_API_BASE_URL (e.g. the Vercel site itself, which answers every path with
  // index.html and HTTP 200) must not show "Server online".
  it.each([
    ['an HTML page', '<!doctype html><html><body><div id="root"></div></body></html>'],
    ['an empty body', ''],
    ['null', null],
    ['another JSON reply', { ok: true }],
    ['a different status', { status: 'starting' }],
  ])('rejects %s', async (_name, data) => {
    vi.spyOn(apiClient, 'request').mockResolvedValue({ data })
    await expect(getHealth()).rejects.toMatchObject({ code: 'invalidResponse' })
  })
})
