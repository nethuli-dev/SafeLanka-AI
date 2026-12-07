import { describe, expect, it } from 'vitest'

import { cancelFailure, httpFailure, networkFailure, timeoutFailure } from '../test/axiosErrors'
import {
  ApiError,
  CANCELLED_ERROR_MESSAGE,
  KNOWLEDGE_BASE_UNAVAILABLE_MESSAGE,
  NETWORK_ERROR_MESSAGE,
  SERVICE_UNAVAILABLE_MESSAGE,
  TIMEOUT_ERROR_MESSAGE,
  UNEXPECTED_ERROR_MESSAGE,
  VALIDATION_ERROR_MESSAGE,
  toApiError,
} from './errors'

describe('toApiError', () => {
  it.each([
    [400, 'Only PDF files are supported.'],
    [409, 'Duplicate document: this PDF has already been uploaded.'],
    [413, 'The file is too large.'],
    [422, 'Password-protected PDFs are not supported.'],
  ])('shows the backend detail for HTTP %i', (status, detail) => {
    const error = toApiError(httpFailure(status, { detail }))
    expect(error).toBeInstanceOf(ApiError)
    expect(error).toMatchObject({ kind: 'http', status, message: detail })
  })

  it.each([
    [429, 'Gemini API rate limit or quota exceeded. Please try again later.', /^Too many requests/],
    [500, 'An unexpected error occurred while answering the question.', /^The server ran into a problem/],
    [502, 'The Gemini API request failed.', /^The AI service could not complete the request/],
    [504, 'The Gemini API request timed out. Please try again later.', /^The AI service took too long/],
  ])('uses a fixed friendly message for HTTP %i', (status, detail, expected) => {
    const error = toApiError(httpFailure(status, { detail }))
    expect(error).toMatchObject({ kind: 'http', status })
    expect(error.message).toMatch(expected)
    expect(error.message).not.toContain('Gemini')
  })

  it.each([
    'Gemini AI is not configured on the server: GEMINI_API_KEY is not set.',
    'Gemini AI is not configured on the server: GEMINI_MODEL is not set.',
    'Gemini AI is misconfigured on the server: the model set in GEMINI_MODEL is not available.',
    'The knowledge base is temporarily unavailable.',
  ])('never shows the backend detail for HTTP 503: %s', (detail) => {
    const error = toApiError(httpFailure(503, { detail }))
    expect(error).toMatchObject({ kind: 'http', status: 503, message: SERVICE_UNAVAILABLE_MESSAGE })
    expect(error.message).toBe('The AI service is temporarily unavailable. Please try again later.')
    expect(error.message).not.toMatch(/GEMINI|configured|knowledge base/i)
  })

  it('uses the same message for HTTP 503 without a detail', () => {
    expect(toApiError(httpFailure(503, 'Service Unavailable')).message).toBe(SERVICE_UNAVAILABLE_MESSAGE)
  })

  it('keeps request-validation issues but never the submitted input', () => {
    const error = toApiError(
      httpFailure(422, {
        detail: [
          {
            type: 'string_too_long',
            loc: ['body', 'question'],
            msg: 'String should have at most 1000 characters',
            input: 'PRIVATE QUESTION TEXT',
          },
        ],
      }),
    )
    expect(error.message).toBe(VALIDATION_ERROR_MESSAGE)
    expect(error.validationIssues).toEqual([
      { type: 'string_too_long', loc: ['body', 'question'], msg: 'String should have at most 1000 characters' },
    ])
    expect(JSON.stringify(error.validationIssues)).not.toContain('PRIVATE QUESTION TEXT')
  })

  it('maps a timeout', () => {
    expect(toApiError(timeoutFailure())).toMatchObject({ kind: 'timeout', status: null, message: TIMEOUT_ERROR_MESSAGE })
  })

  it('maps an unreachable server', () => {
    expect(toApiError(networkFailure())).toMatchObject({ kind: 'network', status: null, message: NETWORK_ERROR_MESSAGE })
  })

  it('maps a cancelled request', () => {
    expect(toApiError(cancelFailure())).toMatchObject({ kind: 'cancelled', message: CANCELLED_ERROR_MESSAGE })
  })

  it('hides the details of unexpected errors', () => {
    const error = toApiError(new TypeError('internal stack detail'))
    expect(error).toMatchObject({ kind: 'unknown', message: UNEXPECTED_ERROR_MESSAGE })
  })

  it('returns an ApiError unchanged', () => {
    const original = new ApiError('x', 'network')
    expect(toApiError(original)).toBe(original)
  })

  describe('HTTP 503 per service', () => {
    const configDetail = { detail: 'Gemini AI is not configured on the server: GEMINI_API_KEY is not set.' }
    const kbDetail = { detail: 'The knowledge base is temporarily unavailable.' }

    it('names the AI service for the Ask endpoint (explicitly or by default)', () => {
      expect(toApiError(httpFailure(503, configDetail), 'ai').message).toBe(
        'The AI service is temporarily unavailable. Please try again later.',
      )
      expect(toApiError(httpFailure(503, configDetail)).message).toBe(SERVICE_UNAVAILABLE_MESSAGE)
    })

    it('names the knowledge base for search and upload', () => {
      const error = toApiError(httpFailure(503, kbDetail), 'knowledge-base')
      expect(error).toMatchObject({ kind: 'http', status: 503, message: KNOWLEDGE_BASE_UNAVAILABLE_MESSAGE })
      expect(error.message).toBe('The knowledge base is temporarily unavailable. Please try again later.')
    })

    it.each(['ai', 'knowledge-base'] as const)('never shows the backend detail for service %s', (service) => {
      const error = toApiError(httpFailure(503, configDetail), service)
      expect(error.message).not.toMatch(/GEMINI|configured|API_KEY/i)
    })

    it('changes only the 503 message: other statuses are the same for every service', () => {
      for (const status of [400, 409, 413, 422, 429, 500, 502, 504]) {
        const body = { detail: `Detail for ${status}.` }
        expect(toApiError(httpFailure(status, body), 'knowledge-base').message).toBe(toApiError(httpFailure(status, body), 'ai').message)
      }
      for (const failure of [timeoutFailure(), networkFailure(), cancelFailure()]) {
        expect(toApiError(failure, 'knowledge-base')).toMatchObject({ kind: toApiError(failure, 'ai').kind })
      }
    })
  })
})
