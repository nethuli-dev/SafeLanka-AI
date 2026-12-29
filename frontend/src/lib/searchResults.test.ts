import { describe, expect, it } from 'vitest'

import { passagePreview, PASSAGE_PREVIEW_LENGTH, usableSearchResults } from './searchResults'

const result = (overrides: Record<string, unknown> = {}) => ({
  text: 'Move to higher ground.',
  filename: 'test-guide.pdf',
  page_number: 3,
  document_id: 'test-document-id',
  chunk_id: 'page-3-chunk-1',
  score: 0.91,
  ...overrides,
})

describe('usableSearchResults', () => {
  it('keeps rank, text, filename and page, in the returned order', () => {
    expect(usableSearchResults([result(), result({ text: 'Second.', page_number: null })])).toEqual({
      results: [
        { rank: 1, text: 'Move to higher ground.', filename: 'test-guide.pdf', pageNumber: 3, origin: null },
        { rank: 2, text: 'Second.', filename: 'test-guide.pdf', pageNumber: null, origin: null },
      ],
      skipped: 0,
    })
  })

  it('never carries the score, document ID or chunk ID', () => {
    const [shown] = usableSearchResults([result()]).results
    expect(Object.keys(shown).sort()).toEqual(['filename', 'origin', 'pageNumber', 'rank', 'text'])
  })

  it('returns nothing for a missing or non-array value', () => {
    for (const value of [undefined, null, {}, 'results']) {
      expect(usableSearchResults(value)).toEqual({ results: [], skipped: 0 })
    }
  })

  it('skips results without passage text, keeping the original rank of the others', () => {
    const { results, skipped } = usableSearchResults([
      result({ text: '' }),
      result({ text: 'Kept.' }),
      result({ text: '   ' }),
      result({ text: 42 }),
      null,
    ])
    expect(results.map((r) => [r.rank, r.text])).toEqual([[2, 'Kept.']])
    expect(skipped).toBe(4)
  })

  it('uses null, not a made-up name, when the filename is missing', () => {
    for (const filename of ['', '  ', undefined, 7]) {
      expect(usableSearchResults([result({ filename })]).results[0].filename).toBeNull()
    }
  })

  it('keeps a recorded origin and never guesses one', () => {
    for (const origin of ['sri_lanka', 'international']) {
      expect(usableSearchResults([result({ origin })]).results[0].origin).toBe(origin)
    }
    for (const origin of [undefined, null, '', 'official', 7]) {
      expect(usableSearchResults([result({ origin })]).results[0].origin).toBeNull()
    }
  })

  it('drops an invalid page number', () => {
    for (const page of [0, -1, 2.5, '3', null]) {
      expect(usableSearchResults([result({ page_number: page })]).results[0].pageNumber).toBeNull()
    }
  })
})

describe('passagePreview', () => {
  it('leaves short and slightly long passages whole', () => {
    expect(passagePreview('Short.')).toBeNull()
    expect(passagePreview('a'.repeat(PASSAGE_PREVIEW_LENGTH + 40))).toBeNull()
  })

  it('shortens a long passage at a word boundary and adds an ellipsis', () => {
    const text = `${'word '.repeat(100)}end`
    const preview = passagePreview(text)!
    expect(preview.endsWith('word…')).toBe(true)
    expect(preview.length).toBeLessThanOrEqual(PASSAGE_PREVIEW_LENGTH + 1)
    expect(text.startsWith(preview.slice(0, -1))).toBe(true)
  })

  it('cuts at the limit when there is no space near it', () => {
    const preview = passagePreview('x'.repeat(1000))!
    expect(preview).toBe(`${'x'.repeat(PASSAGE_PREVIEW_LENGTH)}…`)
  })
})
