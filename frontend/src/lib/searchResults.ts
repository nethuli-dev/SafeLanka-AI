import type { SearchResult, SourceOrigin } from '../api/types'

/**
 * Search results from POST /api/search, checked before display.
 *
 * The backend passes stored fields through without validating them, so a
 * result is shown only if it has passage text. Only the rank, filename, page,
 * origin and text are displayed: never the similarity score, document ID or chunk ID.
 */
export interface DisplaySearchResult {
  /** 1-based position in the order the backend returned (best match first). */
  rank: number
  text: string
  /** Null when the stored filename is missing; never replaced by a made-up name. */
  filename: string | null
  pageNumber: number | null
  /** Null when not recorded; never guessed. */
  origin: SourceOrigin | null
}

export interface UsableSearchResults {
  results: DisplaySearchResult[]
  /** Results left out because they had no passage text. */
  skipped: number
}

function isPositiveInteger(value: unknown): value is number {
  return typeof value === 'number' && Number.isInteger(value) && value > 0
}

export function usableSearchResults(value: unknown): UsableSearchResults {
  if (!Array.isArray(value)) return { results: [], skipped: 0 }

  const results: DisplaySearchResult[] = []
  ;(value as Partial<SearchResult>[]).forEach((record, index) => {
    const text = typeof record?.text === 'string' ? record.text.trim() : ''
    if (!text) return
    const filename = typeof record?.filename === 'string' ? record.filename.trim() : ''
    results.push({
      rank: index + 1,
      text,
      filename: filename || null,
      pageNumber: isPositiveInteger(record?.page_number) ? record.page_number : null,
      origin: record?.origin === 'sri_lanka' || record?.origin === 'international' ? record.origin : null,
    })
  })
  return { results, skipped: value.length - results.length }
}

/** Passages longer than this are shown shortened, with a control to show all. */
export const PASSAGE_PREVIEW_LENGTH = 320

/**
 * The start of a long passage, cut at a word boundary when one is near, with
 * "…" added. Returns null when the passage is short enough to show in full.
 */
export function passagePreview(text: string, limit = PASSAGE_PREVIEW_LENGTH): string | null {
  // A little slack, so a passage is never shortened by only a few characters.
  if (text.length <= limit + 40) return null
  const cut = text.slice(0, limit)
  const lastSpace = cut.search(/\s\S*$/)
  const end = lastSpace > limit * 0.6 ? lastSpace : limit
  return `${cut.slice(0, end).trimEnd()}…`
}
