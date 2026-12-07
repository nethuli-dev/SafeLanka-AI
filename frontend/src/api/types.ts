/**
 * Types for the SafeLanka AI backend API.
 *
 * They mirror the FastAPI/Pydantic models in backend/app/api (see /openapi.json).
 * Keep them in sync when the backend schemas change.
 */

// --- /api/ask (backend/app/api/ask.py) ------------------------------------------

/** Same limits as the backend's AskRequest. */
export const QUESTION_MAX_LENGTH = 1000
export const TOP_K_MIN = 1
export const TOP_K_MAX = 10
export const TOP_K_DEFAULT = 5

export interface AskRequest {
  question: string
  /** 1–10, default 5. */
  top_k?: number
  /** -1 to 1; null or omitted disables score filtering (the default). */
  min_score?: number | null
}

/** "answered" means Gemini produced an answer; every other status carries a fixed message. */
export type AskStatus =
  | 'answered'
  | 'no_documents'
  | 'no_relevant_evidence'
  | 'evidence_too_large'
  | 'insufficient_evidence'

/** Result of checking the answer's [n] citations; null unless status is "answered". */
export type CitationStatus = 'valid' | 'partially_valid' | 'invalid' | 'missing'

/** Evidence that was sent to Gemini. */
export interface AskSource {
  source_id: number
  filename: string
  page_number: number | null
  document_id: string
  /** True only if the answer cites this source with a valid [n]. */
  cited: boolean
}

export interface AskResponse {
  answer: string
  status: AskStatus
  sources: AskSource[]
  source_ids: number[]
  model: string | null
  citation_status: CitationStatus | null
  cited_source_ids: number[]
  /** Exact text of citations that did not match any source, e.g. "[7]". */
  invalid_citations: string[]
}

// --- /api/search (backend/app/api/search.py) ------------------------------------

export interface SearchRequest {
  query: string
  top_k?: number
}

export interface SearchResult {
  text: string
  filename: string
  page_number: number | null
  document_id: string
  chunk_id: string
  score: number
}

export interface SearchResponse {
  query: string
  top_k: number
  total_results: number
  results: SearchResult[]
  message: string
}

// --- /api/documents/upload (backend/app/api/documents.py) -----------------------

export interface DocumentUploadResponse {
  message: string
  document_id: string
  filename: string
  file_hash: string
  total_pages: number
  total_chunks: number
  stored_vectors: number
}

// --- /health (backend/app/main.py) ----------------------------------------------

export interface HealthResponse {
  status: string
  application: string
}

// --- Errors -------------------------------------------------------------------

/** One entry of FastAPI's request-validation error (HTTP 422). */
export interface ValidationIssue {
  loc: (string | number)[]
  msg: string
  type: string
}

/** Error body: a message string, or validation issues for request-validation 422s. */
export interface ApiErrorBody {
  detail: string | ValidationIssue[]
}
