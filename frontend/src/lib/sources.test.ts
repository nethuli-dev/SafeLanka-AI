import { describe, expect, it } from 'vitest'

import { linkableSourceIds, unmatchedCitations, usableSources } from './sources'

const source = (overrides: Record<string, unknown> = {}) => ({
  source_id: 1,
  filename: 'test-guide.pdf',
  page_number: 4,
  document_id: 'test-doc',
  cited: true,
  ...overrides,
})

describe('usableSources', () => {
  it('keeps the fields the backend returns', () => {
    expect(usableSources([source()])).toEqual({
      sources: [{ sourceId: 1, filename: 'test-guide.pdf', pageNumber: 4, cited: true, origin: null }],
      skipped: 0,
    })
  })

  it('keeps several sources in order, including gaps in the IDs', () => {
    const { sources } = usableSources([source({ source_id: 1 }), source({ source_id: 3, cited: false })])
    expect(sources.map((s) => [s.sourceId, s.cited])).toEqual([
      [1, true],
      [3, false],
    ])
  })

  it('returns nothing for a missing or non-array value', () => {
    for (const value of [undefined, null, {}, 'sources', 3]) {
      expect(usableSources(value)).toEqual({ sources: [], skipped: 0 })
    }
    expect(usableSources([])).toEqual({ sources: [], skipped: 0 })
  })

  it('keeps a source without a page number, with no page', () => {
    expect(usableSources([source({ page_number: null })]).sources[0].pageNumber).toBeNull()
    expect(usableSources([source({ page_number: undefined })]).sources[0].pageNumber).toBeNull()
  })

  it('drops an invalid page number but keeps the source', () => {
    for (const page of [0, -2, 1.5, '4', NaN]) {
      const { sources, skipped } = usableSources([source({ page_number: page })])
      expect(sources[0].pageNumber).toBeNull()
      expect(skipped).toBe(0)
    }
  })

  it('skips records without a usable ID or filename, and duplicates', () => {
    const { sources, skipped } = usableSources([
      source({ source_id: 1 }),
      source({ source_id: 0 }),
      source({ source_id: -1 }),
      source({ source_id: 2.5 }),
      source({ source_id: '3' }),
      source({ source_id: 4, filename: '' }),
      source({ source_id: 5, filename: '   ' }),
      source({ source_id: 6, filename: undefined }),
      source({ source_id: 1, filename: 'duplicate.pdf' }),
      null,
      'not a record',
    ])
    expect(sources.map((s) => s.sourceId)).toEqual([1])
    expect(sources[0].filename).toBe('test-guide.pdf')
    expect(skipped).toBe(10)
  })

  it('treats anything but cited === true as not cited', () => {
    for (const cited of [false, undefined, 'true', 1]) {
      expect(usableSources([source({ cited })]).sources[0].cited).toBe(false)
    }
  })

  it('keeps only the two documented origins; anything else is unknown', () => {
    for (const origin of ['sri_lanka', 'international']) {
      expect(usableSources([source({ origin })]).sources[0].origin).toBe(origin)
    }
    for (const origin of [undefined, null, '', 'official', 'constructor', 1]) {
      expect(usableSources([source({ origin })]).sources[0].origin).toBeNull()
    }
  })

  it('trims the filename', () => {
    expect(usableSources([source({ filename: '  guide.pdf  ' })]).sources[0].filename).toBe('guide.pdf')
  })
})

describe('linkableSourceIds', () => {
  const { sources } = usableSources([
    source({ source_id: 1, cited: true }),
    source({ source_id: 2, cited: false }),
    source({ source_id: 3, cited: true }),
  ])

  it('links only sources that are cited, verified by the backend and shown as a card', () => {
    // 2: listed as cited by the backend but its card says not cited (inconsistent) -> no link.
    // 3: card says cited but the backend did not verify it -> no link.
    // 9: verified but there is no card for it -> no link.
    expect(linkableSourceIds({ cited_source_ids: [1, 2, 9] }, sources)).toEqual(new Set([1]))
  })

  it('links nothing when cited_source_ids is missing', () => {
    expect(linkableSourceIds({ cited_source_ids: undefined as unknown as number[] }, sources)).toEqual(new Set())
  })
})

describe('unmatchedCitations', () => {
  it('keeps non-empty strings only', () => {
    expect(unmatchedCitations(['[7]', ' [1-3] ', '', 5, null])).toEqual(['[7]', '[1-3]'])
    expect(unmatchedCitations(undefined)).toEqual([])
  })
})
