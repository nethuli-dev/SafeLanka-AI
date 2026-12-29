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

/** Answer languages accepted by the backend: English, Sinhala, Tamil. */
export type AnswerLanguage = 'en' | 'si' | 'ta'

export interface AskRequest {
  question: string
  /** 1–10, default 5. */
  top_k?: number
  /** -1 to 1; null or omitted disables score filtering (the default). */
  min_score?: number | null
  /**
   * The answer language. A Sinhala or Tamil question is translated to English
   * for searching only; the answer is written from the original question.
   * Omitted: the answer follows the question's language (older behaviour).
   */
  language?: AnswerLanguage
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

export type SourceOrigin = 'sri_lanka' | 'international'

/** Evidence that was sent to Gemini. */
export interface AskSource {
  source_id: number
  filename: string
  page_number: number | null
  document_id: string
  /** True only if the answer cites this source with a valid [n]. */
  cited: boolean
  /**
   * Who published the document, or null when that is not recorded. Not a claim
   * that it is approved or current. Optional: older backends do not send it.
   */
  origin?: SourceOrigin | null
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
  /**
   * The language the backend asked Gemini to answer in: "en" for the fixed
   * messages, null when no language was sent. It is not a check of the text,
   * so the model may still have answered in another language. Optional:
   * older backends do not send it, so treat it as untrusted input.
   */
  answer_language?: AnswerLanguage | null
  /** True only if the search used an English translation of the question. */
  query_translated?: boolean
}

// --- /api/search (backend/app/api/search.py) ------------------------------------

/** Same limits as the backend's SearchRequest (top_k uses TOP_K_MIN/MAX/DEFAULT). */
export const SEARCH_QUERY_MAX_LENGTH = 1000

/** The fixed `message` values /api/search returns. */
export const SEARCH_MESSAGES = {
  noCollection: 'No knowledge collection found. Upload a PDF document first.',
  noResults: 'No matching results found.',
  success: 'Search completed successfully.',
} as const

export interface SearchRequest {
  query: string
  top_k?: number
}

/**
 * One matching passage, best match first. The backend passes these fields from
 * the knowledge base without validating them, so they are checked before
 * display (lib/searchResults.ts).
 */
export interface SearchResult {
  text: string
  filename: string
  page_number: number | null
  document_id: string
  chunk_id: string
  /** Raw cosine similarity, used only for ordering: never shown as confidence or accuracy. */
  score: number
  /** Who published the document; null or missing when not recorded. */
  origin?: SourceOrigin | null
}

export interface SearchResponse {
  query: string
  top_k: number
  total_results: number
  results: SearchResult[]
  message: string
}

// --- /api/documents/upload (backend/app/api/documents.py) -----------------------

/** Backend limits: MAX_FILE_SIZE in documents.py and MAX_PDF_PAGES in pdf_service.py. */
export const UPLOAD_MAX_BYTES = 15 * 1024 * 1024
export const UPLOAD_MAX_PAGES = 300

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
