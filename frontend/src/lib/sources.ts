import type { AskResponse, AskSource, SourceOrigin } from '../api/types'

/**
 * Source records from POST /api/ask, checked before display.
 *
 * Each source is a passage that was sent to the AI. The backend returns only
 * source_id, filename, page_number, document_id, cited and origin (backend
 * app/api/ask.py, AskSource): no passage text, URL, title or score. Records
 * that are incomplete are left out rather than shown with made-up values.
 */
export interface DisplaySource {
  sourceId: number
  filename: string
  /** 1-based PDF page, or null when the backend has none. */
  pageNumber: number | null
  /** True only if the answer cites this source with a valid [n]. */
  cited: boolean
  /** Who published the document, or null when unknown. */
  origin: SourceOrigin | null
}

export interface UsableSources {
  sources: DisplaySource[]
  /** Records that could not be shown (missing or invalid id or filename, or duplicates). */
  skipped: number
}

function isPositiveInteger(value: unknown): value is number {
  return typeof value === 'number' && Number.isInteger(value) && value > 0
}

export function usableSources(value: unknown): UsableSources {
  if (!Array.isArray(value)) return { sources: [], skipped: 0 }

  const seen = new Set<number>()
  const sources: DisplaySource[] = []
  for (const record of value as Partial<AskSource>[]) {
    const filename = typeof record?.filename === 'string' ? record.filename.trim() : ''
    if (!record || !isPositiveInteger(record.source_id) || !filename || seen.has(record.source_id)) continue
    seen.add(record.source_id)
    sources.push({
      sourceId: record.source_id,
      filename,
      // Optional: an invalid page is dropped, the source is still shown.
      pageNumber: isPositiveInteger(record.page_number) ? record.page_number : null,
      cited: record.cited === true,
      // Only the documented values: anything else is unknown, never guessed.
      origin: record.origin === 'sri_lanka' || record.origin === 'international' ? record.origin : null,
    })
  }
  return { sources, skipped: value.length - sources.length }
}

/**
 * Source IDs that [n] references in the answer may link to: the backend
 * verified them (cited_source_ids), and a shown source card has that ID and
 * is marked cited. Anything inconsistent is not linked.
 */
export function linkableSourceIds(response: Pick<AskResponse, 'cited_source_ids'>, sources: DisplaySource[]): Set<number> {
  const verified = new Set(Array.isArray(response.cited_source_ids) ? response.cited_source_ids : [])
  return new Set(sources.filter((source) => source.cited && verified.has(source.sourceId)).map((source) => source.sourceId))
}

/**
 * True if the answer relies on international guidance: it cites such a source,
 * or it cites nothing and such a source was among those sent to the AI.
 */
export function usesInternationalSource(sources: DisplaySource[]): boolean {
  const cited = sources.filter((source) => source.cited)
  return (cited.length > 0 ? cited : sources).some((source) => source.origin === 'international')
}

/** The answer's unmatched citation texts (e.g. "[7]"), for display as plain text. */
export function unmatchedCitations(value: unknown): string[] {
  if (!Array.isArray(value)) return []
  return value.filter((item): item is string => typeof item === 'string' && item.trim() !== '').map((item) => item.trim())
}
