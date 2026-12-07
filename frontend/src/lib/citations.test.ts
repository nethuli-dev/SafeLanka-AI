import { describe, expect, it } from 'vitest'

import { splitCitations, type AnswerSegment } from './citations'

const joined = (segments: AnswerSegment[]) => segments.map((s) => (typeof s === 'string' ? s : s.text)).join('')

describe('splitCitations', () => {
  it('returns the text unchanged when nothing can be linked', () => {
    expect(splitCitations('Move to higher ground [1].', new Set())).toEqual(['Move to higher ground [1].'])
  })

  it('splits out linkable [n] references', () => {
    expect(splitCitations('Move [1] now [2].', new Set([1, 2]))).toEqual([
      'Move ',
      { sourceId: 1, text: '[1]' },
      ' now ',
      { sourceId: 2, text: '[2]' },
      '.',
    ])
  })

  it('handles adjacent references such as [2][3]', () => {
    expect(splitCitations('Pack water [2][3].', new Set([2, 3]))).toEqual([
      'Pack water ',
      { sourceId: 2, text: '[2]' },
      { sourceId: 3, text: '[3]' },
      '.',
    ])
  })

  it('leaves references to other IDs as text', () => {
    expect(splitCitations('A [1] B [7].', new Set([1]))).toEqual(['A ', { sourceId: 1, text: '[1]' }, ' B [7].'])
  })

  it('never links forms the backend does not accept as a citation', () => {
    const linkable = new Set([1, 2, 3])
    for (const text of ['[01]', '[ 1 ]', '[1-3]', '[1, 2]', '[Source 1]', '[1](https://example.com)', '[0]', '[1234567]']) {
      expect(splitCitations(`See ${text}.`, linkable)).toEqual([`See ${text}.`])
    }
  })

  it('links a reference at the start and end of the text', () => {
    expect(splitCitations('[1]', new Set([1]))).toEqual([{ sourceId: 1, text: '[1]' }])
  })

  it('always keeps every character of the text', () => {
    const text = 'ගංවතුර [1], வெள்ளம் [2][9] and [1](x) <b>[3]</b>'
    expect(joined(splitCitations(text, new Set([1, 2, 3])))).toBe(text)
  })
})
