import axios from 'axios'

import type { ApiErrorBody, ValidationIssue } from './types'

/**
 * network   – the server could not be reached (offline, wrong URL, CORS, server down)
 * timeout   – no response in time
 * cancelled – the request was aborted by the app (e.g. the user left the page)
 * http      – the server answered with an error status
 * unknown   – anything else (a bug); details are never shown to users
 */
export type ApiErrorKind = 'network' | 'timeout' | 'cancelled' | 'http' | 'unknown'

/** A failed API call, with a message that is safe to show to users. */
export class ApiError extends Error {
  readonly kind: ApiErrorKind
  /** HTTP status code for "http" errors, otherwise null. */
  readonly status: number | null
  /** Field problems from FastAPI request validation (422), if any. */
  readonly validationIssues: ValidationIssue[]

  constructor(
    message: string,
    kind: ApiErrorKind,
    status: number | null = null,
    validationIssues: ValidationIssue[] = [],
  ) {
    super(message)
    this.name = 'ApiError'
    this.kind = kind
    this.status = status
    this.validationIssues = validationIssues
  }
}

export const NETWORK_ERROR_MESSAGE =
  'Cannot reach the SafeLanka AI server. Check your connection and try again.'
export const TIMEOUT_ERROR_MESSAGE = 'The server took too long to respond. Please try again.'
export const CANCELLED_ERROR_MESSAGE = 'The request was cancelled.'
export const VALIDATION_ERROR_MESSAGE = 'Please check your input and try again.'
export const UNEXPECTED_ERROR_MESSAGE = 'Something went wrong. Please try again.'
/** HTTP 503 from /api/ask: the AI service (Gemini) or the knowledge base behind it is unavailable. */
export const SERVICE_UNAVAILABLE_MESSAGE = 'The AI service is temporarily unavailable. Please try again later.'
/** HTTP 502, 503 and 504 from /api/search and /api/documents/upload: embedding model or Qdrant unavailable. */
export const KNOWLEDGE_BASE_UNAVAILABLE_MESSAGE = 'The knowledge base is temporarily unavailable. Please try again later.'

/**
 * Which backend service a request depends on. It only changes the messages for
 * HTTP 502, 503 and 504, so a failure is described accurately for each endpoint.
 */
export type ApiService = 'ai' | 'knowledge-base'

/**
 * Bad gateway, unavailable and gateway timeout, per service. Their server text
 * (or a proxy's error page) is never shown.
 */
const SERVICE_MESSAGES: Record<ApiService, Record<502 | 503 | 504, string>> = {
  ai: {
    502: 'The AI service could not complete the request. Please try again.',
    503: SERVICE_UNAVAILABLE_MESSAGE,
    504: 'The AI service took too long to respond. Please try again.',
  },
  'knowledge-base': {
    502: KNOWLEDGE_BASE_UNAVAILABLE_MESSAGE,
    503: KNOWLEDGE_BASE_UNAVAILABLE_MESSAGE,
    504: KNOWLEDGE_BASE_UNAVAILABLE_MESSAGE,
  },
}

/** Messages for other statuses whose server text is not meant for end users. */
const STATUS_MESSAGES: Record<number, string> = {
  429: 'Too many requests right now. Please wait a moment and try again.',
  500: 'The server ran into a problem. Please try again.',
}

function isValidationIssue(value: unknown): value is ValidationIssue {
  return (
    typeof value === 'object' &&
    value !== null &&
    typeof (value as ValidationIssue).msg === 'string' &&
    Array.isArray((value as ValidationIssue).loc)
  )
}

function isErrorBody(value: unknown): value is ApiErrorBody {
  return typeof value === 'object' && value !== null && 'detail' in value
}

/**
 * Build the user-facing message for an HTTP error.
 *
 * The backend returns fixed, safe `detail` strings for client errors
 * (400/409/413/422), so those are shown as they are. For other statuses a
 * friendly fixed message is used; 503 details in particular can name server
 * settings (e.g. a missing GEMINI_API_KEY), so they are never shown, and 502,
 * 503 and 504 messages name the service that failed instead. Validation issue
 * lists are never echoed (their `input` field can contain the submitted data).
 */
function httpError(status: number, body: unknown, service: ApiService): ApiError {
  if (isErrorBody(body) && Array.isArray(body.detail)) {
    return new ApiError(
      VALIDATION_ERROR_MESSAGE,
      'http',
      status,
      body.detail.filter(isValidationIssue).map(({ loc, msg, type }) => ({ loc, msg, type })),
    )
  }

  const detail = isErrorBody(body) && typeof body.detail === 'string' ? body.detail.trim() : ''
  const showDetail = detail !== '' && status >= 400 && status < 500 && status !== 429
  if (showDetail) return new ApiError(detail, 'http', status)
  const fixed = status === 502 || status === 503 || status === 504 ? SERVICE_MESSAGES[service][status] : STATUS_MESSAGES[status]
  return new ApiError(fixed ?? UNEXPECTED_ERROR_MESSAGE, 'http', status)
}

/**
 * Convert anything thrown by an API call into an ApiError.
 *
 * `service` defaults to "ai" (the Ask endpoint), which keeps earlier behaviour.
 */
export function toApiError(error: unknown, service: ApiService = 'ai'): ApiError {
  if (error instanceof ApiError) {
    return error
  }
  if (axios.isCancel(error)) {
    return new ApiError(CANCELLED_ERROR_MESSAGE, 'cancelled')
  }
  if (axios.isAxiosError(error)) {
    if (error.response) {
      return httpError(error.response.status, error.response.data, service)
    }
    if (error.code === 'ECONNABORTED' || error.code === 'ETIMEDOUT') {
      return new ApiError(TIMEOUT_ERROR_MESSAGE, 'timeout')
    }
    return new ApiError(NETWORK_ERROR_MESSAGE, 'network')
  }
  return new ApiError(UNEXPECTED_ERROR_MESSAGE, 'unknown')
}
