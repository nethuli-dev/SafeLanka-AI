import { en } from '../i18n/messages/en'
import { ApiError } from './errors'
import type { AskResponse, DocumentUploadResponse, HealthResponse, SearchResponse } from './types'

/**
 * Shape checks for successful (HTTP 2xx) response bodies, before any page uses
 * them.
 *
 * A proxy, a misconfigured server or a truncated reply can return HTTP 200
 * with an empty, null or non-JSON body. Such a body becomes an ApiError with
 * code "invalidResponse", shown as a translated error, instead of crashing a
 * page or appearing as an empty result.
 *
 * Only the top level is checked: the fields inside (sources, citations,
 * search results, language metadata) are already validated where they are
 * displayed, and an unknown answer status keeps its own general message.
 * Valid bodies are returned unchanged (the same object).
 */

export const INVALID_RESPONSE_MESSAGE = en.errors.invalidResponse

function invalidResponse(): ApiError {
  return new ApiError(INVALID_RESPONSE_MESSAGE, 'unknown', null, [], 'invalidResponse')
}

/** A JSON object (not null, not an array, not text). */
function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

/**
 * /api/ask: needs a string `status` and a string `answer`. An "answered"
 * result must have answer text, so an empty successful answer is never shown.
 */
export function parseAskResponse(body: unknown): AskResponse {
  if (!isRecord(body) || typeof body.status !== 'string' || body.status === '' || typeof body.answer !== 'string') {
    throw invalidResponse()
  }
  if (body.status === 'answered' && body.answer.trim() === '') throw invalidResponse()
  return body as unknown as AskResponse
}

/**
 * /api/search: needs a `results` list. A missing list is an error rather than
 * "no results", which would wrongly say that nothing matched.
 */
export function parseSearchResponse(body: unknown): SearchResponse {
  if (!isRecord(body) || !Array.isArray(body.results)) throw invalidResponse()
  return body as unknown as SearchResponse
}

/**
 * /health: needs `status: "healthy"`, the backend's own reply. Anything else
 * (for example the frontend's own index.html, when VITE_API_BASE_URL names the
 * wrong host) must not be reported as the server being online.
 */
export function parseHealthResponse(body: unknown): HealthResponse {
  if (!isRecord(body) || body.status !== 'healthy') throw invalidResponse()
  return body as unknown as HealthResponse
}

/**
 * /api/documents/upload: needs an object. Its fields are only displayed, so a
 * missing one shows as blank rather than turning a stored upload into an error.
 */
export function parseUploadResponse(body: unknown): DocumentUploadResponse {
  if (!isRecord(body)) throw invalidResponse()
  return body as unknown as DocumentUploadResponse
}
