import axios from 'axios'

import { en } from '../i18n/messages/en'
import type { ApiErrorBody, ValidationIssue } from './types'

/**
 * network   – the server could not be reached (offline, wrong URL, CORS, server down)
 * timeout   – no response in time
 * cancelled – the request was aborted by the app (e.g. the user left the page)
 * http      – the server answered with an error status
 * unknown   – anything else (a bug); details are never shown to users
 */
export type ApiErrorKind = 'network' | 'timeout' | 'cancelled' | 'http' | 'unknown'

/**
 * Which fixed message an error carries, so the page can show it in the
 * selected language (keys of the `errors` dictionary). "server_detail" means
 * the message is the backend's own text for a client error (4xx).
 */
export type ApiErrorCode = keyof typeof en.errors | 'server_detail'

/** A failed API call, with a message that is safe to show to users. */
export class ApiError extends Error {
  readonly kind: ApiErrorKind
  /** HTTP status code for "http" errors, otherwise null. */
  readonly status: number | null
  /** Field problems from FastAPI request validation (422), if any. */
  readonly validationIssues: ValidationIssue[]
  /** The message's identity, for translation. `message` stays the English text. */
  readonly code: ApiErrorCode

  constructor(
    message: string,
    kind: ApiErrorKind,
    status: number | null = null,
    validationIssues: ValidationIssue[] = [],
    code: ApiErrorCode = 'unexpected',
  ) {
    super(message)
    this.name = 'ApiError'
    this.kind = kind
    this.status = status
    this.validationIssues = validationIssues
    this.code = code
  }
}

// English texts (the i18n reference dictionary); pages translate them by `code`.
export const NETWORK_ERROR_MESSAGE = en.errors.network
export const TIMEOUT_ERROR_MESSAGE = en.errors.timeout
export const CANCELLED_ERROR_MESSAGE = en.errors.cancelled
export const VALIDATION_ERROR_MESSAGE = en.errors.validation
export const UNEXPECTED_ERROR_MESSAGE = en.errors.unexpected
/** HTTP 503 from /api/ask: the AI service (Gemini) or the knowledge base behind it is unavailable. */
export const SERVICE_UNAVAILABLE_MESSAGE = en.errors.aiUnavailable
/** HTTP 502, 503 and 504 from /api/search and /api/documents/upload: embedding model or Qdrant unavailable. */
export const KNOWLEDGE_BASE_UNAVAILABLE_MESSAGE = en.errors.knowledgeBaseUnavailable

/**
 * Which backend service a request depends on. It only changes the messages for
 * HTTP 502, 503 and 504, so a failure is described accurately for each endpoint.
 */
export type ApiService = 'ai' | 'knowledge-base'

/**
 * Bad gateway, unavailable and gateway timeout, per service. Their server text
 * (or a proxy's error page) is never shown.
 */
const SERVICE_CODES: Record<ApiService, Record<502 | 503 | 504, keyof typeof en.errors>> = {
  ai: { 502: 'aiFailed', 503: 'aiUnavailable', 504: 'aiTimeout' },
  'knowledge-base': {
    502: 'knowledgeBaseUnavailable',
    503: 'knowledgeBaseUnavailable',
    504: 'knowledgeBaseUnavailable',
  },
}

/** Messages for other statuses whose server text is not meant for end users. */
const STATUS_CODES: Record<number, keyof typeof en.errors> = {
  429: 'rateLimited',
  500: 'serverError',
}

/** An ApiError carrying the English text of one fixed message. */
function fixedError(code: keyof typeof en.errors, kind: ApiErrorKind, status: number | null = null, issues: ValidationIssue[] = []) {
  return new ApiError(en.errors[code], kind, status, issues, code)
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
    return fixedError(
      'validation',
      'http',
      status,
      body.detail.filter(isValidationIssue).map(({ loc, msg, type }) => ({ loc, msg, type })),
    )
  }

  const detail = isErrorBody(body) && typeof body.detail === 'string' ? body.detail.trim() : ''
  const showDetail = detail !== '' && status >= 400 && status < 500 && status !== 429
  if (showDetail) return new ApiError(detail, 'http', status, [], 'server_detail')
  const code = status === 502 || status === 503 || status === 504 ? SERVICE_CODES[service][status] : STATUS_CODES[status]
  return fixedError(code ?? 'unexpected', 'http', status)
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
    return fixedError('cancelled', 'cancelled')
  }
  if (axios.isAxiosError(error)) {
    if (error.response) {
      return httpError(error.response.status, error.response.data, service)
    }
    if (error.code === 'ECONNABORTED' || error.code === 'ETIMEDOUT') {
      return fixedError('timeout', 'timeout')
    }
    return fixedError('network', 'network')
  }
  return fixedError('unexpected', 'unknown')
}
