/**
 * Find the [n] citations in an answer that can link to a source card.
 *
 * Mirrors the backend rule (app/services/citation_service.py): a valid
 * citation is exactly "[n]" (digits, no leading zero, at most 6) that is not
 * followed by "(" (that would be a Markdown link). Only IDs in `linkable` are
 * returned as citations; everything else, including "[7]" or "[1-3]", stays
 * plain text. The text itself is never changed.
 */

export type AnswerSegment = string | { sourceId: number; text: string }

const CITATION = /\[([1-9]\d{0,5})\](?!\()/g

export function splitCitations(text: string, linkable: ReadonlySet<number>): AnswerSegment[] {
  if (linkable.size === 0) return [text]

  const segments: AnswerSegment[] = []
  let last = 0
  for (const match of text.matchAll(CITATION)) {
    const sourceId = Number(match[1])
    if (!linkable.has(sourceId)) continue
    if (match.index > last) segments.push(text.slice(last, match.index))
    segments.push({ sourceId, text: match[0] })
    last = match.index + match[0].length
  }
  if (last < text.length) segments.push(text.slice(last))
  return segments
}
