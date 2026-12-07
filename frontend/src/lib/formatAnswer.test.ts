import { describe, expect, it } from 'vitest'

import { formatAnswer } from './formatAnswer'

describe('formatAnswer', () => {
  it('returns no blocks for empty or whitespace-only text', () => {
    expect(formatAnswer('')).toEqual([])
    expect(formatAnswer('  \n\n \t ')).toEqual([])
  })

  it('keeps a single paragraph as it is', () => {
    expect(formatAnswer('Move to higher ground [1].')).toEqual([
      { kind: 'paragraph', text: 'Move to higher ground [1].' },
    ])
  })

  it('splits paragraphs on blank lines and keeps single line breaks', () => {
    expect(formatAnswer('First line.\nSecond line.\n\n\nNext paragraph.')).toEqual([
      { kind: 'paragraph', text: 'First line.\nSecond line.' },
      { kind: 'paragraph', text: 'Next paragraph.' },
    ])
  })

  it('normalises Windows and old Mac line endings', () => {
    expect(formatAnswer('One.\r\n\r\nTwo.\rThree.')).toEqual([
      { kind: 'paragraph', text: 'One.' },
      { kind: 'paragraph', text: 'Two.\nThree.' },
    ])
  })

  it('reads a numbered list with "." or ")" and keeps the numbers', () => {
    expect(formatAnswer('Steps:\n1. Switch off the power [1].\n2) Move to higher ground [2].')).toEqual([
      { kind: 'paragraph', text: 'Steps:' },
      {
        kind: 'numbered',
        items: [
          { number: 1, text: 'Switch off the power [1].' },
          { number: 2, text: 'Move to higher ground [2].' },
        ],
      },
    ])
  })

  it('keeps a numbered list together across blank lines', () => {
    expect(formatAnswer('1. First.\n\n2. Second.\n\n3. Third.')).toEqual([
      {
        kind: 'numbered',
        items: [
          { number: 1, text: 'First.' },
          { number: 2, text: 'Second.' },
          { number: 3, text: 'Third.' },
        ],
      },
    ])
  })

  it('keeps numbering exactly as written, even when it does not start at 1', () => {
    expect(formatAnswer('3. Third.\n5. Fifth.')).toEqual([
      {
        kind: 'numbered',
        items: [
          { number: 3, text: 'Third.' },
          { number: 5, text: 'Fifth.' },
        ],
      },
    ])
  })

  it('reads bulleted lists with -, * or •', () => {
    expect(formatAnswer('- Water [1]\n* Torch [2]\n• Radio [3]')).toEqual([
      { kind: 'bulleted', items: ['Water [1]', 'Torch [2]', 'Radio [3]'] },
    ])
  })

  it('adds a line directly under a list item to that item', () => {
    expect(formatAnswer('1. Pack water.\n   At least three days.\n2. Pack a torch.')).toEqual([
      {
        kind: 'numbered',
        items: [
          { number: 1, text: 'Pack water.\nAt least three days.' },
          { number: 2, text: 'Pack a torch.' },
        ],
      },
    ])
  })

  it('starts a paragraph after a list when a blank line separates them', () => {
    expect(formatAnswer('1. Pack water.\n\nStay tuned to official announcements [2].')).toEqual([
      { kind: 'numbered', items: [{ number: 1, text: 'Pack water.' }] },
      { kind: 'paragraph', text: 'Stay tuned to official announcements [2].' },
    ])
  })

  it('separates a numbered list from a following bulleted list', () => {
    expect(formatAnswer('1. One.\n- Bullet.')).toEqual([
      { kind: 'numbered', items: [{ number: 1, text: 'One.' }] },
      { kind: 'bulleted', items: ['Bullet.'] },
    ])
  })

  it('does not treat other text as list markers', () => {
    expect(formatAnswer('**Important:** read this.\n2024. A year, not a step.\n-1 degrees\n1.5 metres of water')).toEqual([
      {
        kind: 'paragraph',
        text: '**Important:** read this.\n2024. A year, not a step.\n-1 degrees\n1.5 metres of water',
      },
    ])
  })

  it('works for Sinhala and Tamil text', () => {
    expect(formatAnswer('ගංවතුරකදී:\n1. උස් ස්ථානයකට යන්න [1].\n\nவெள்ளத்தின் போது [2].')).toEqual([
      { kind: 'paragraph', text: 'ගංවතුරකදී:' },
      { kind: 'numbered', items: [{ number: 1, text: 'උස් ස්ථානයකට යන්න [1].' }] },
      { kind: 'paragraph', text: 'வெள்ளத்தின் போது [2].' },
    ])
  })
})
