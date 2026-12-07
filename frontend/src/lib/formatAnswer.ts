/**
 * Split a plain-text answer into paragraphs and lists for display.
 *
 * The backend returns `answer` as plain text, and its prompt asks Gemini to
 * "present procedures and safety steps as a numbered list". So this only
 * recognises what plain text itself expresses:
 *
 * - paragraphs, separated by blank lines (single line breaks are kept);
 * - numbered list items: `1. text` or `1) text`;
 * - bulleted list items: `- text`, `* text` or `• text`.
 *
 * Nothing else is interpreted (no Markdown emphasis, links or HTML): the
 * text is always rendered as text, never as markup.
 */

export type AnswerBlock =
  | { kind: 'paragraph'; text: string }
  | { kind: 'numbered'; items: { number: number; text: string }[] }
  | { kind: 'bulleted'; items: string[] }

const NUMBERED_ITEM = /^\s*(\d{1,3})[.)]\s+(.*)$/
const BULLETED_ITEM = /^\s*[-*•]\s+(.*)$/

export function formatAnswer(answer: string): AnswerBlock[] {
  const blocks: AnswerBlock[] = []
  let current: AnswerBlock | null = null
  let afterBlankLine = false

  const close = () => {
    if (current) blocks.push(current)
    current = null
  }

  for (const rawLine of answer.replace(/\r\n?/g, '\n').split('\n')) {
    const line = rawLine.trim()
    if (!line) {
      if (current?.kind === 'paragraph') close()
      // A list may continue after a blank line (e.g. "1. …\n\n2. …").
      afterBlankLine = true
      continue
    }

    const numbered = NUMBERED_ITEM.exec(rawLine)
    const bulleted = numbered ? null : BULLETED_ITEM.exec(rawLine)

    if (numbered) {
      const item = { number: Number(numbered[1]), text: numbered[2].trim() }
      if (current?.kind === 'numbered') current.items.push(item)
      else {
        close()
        current = { kind: 'numbered', items: [item] }
      }
    } else if (bulleted) {
      const item = bulleted[1].trim()
      if (current?.kind === 'bulleted') current.items.push(item)
      else {
        close()
        current = { kind: 'bulleted', items: [item] }
      }
    } else if (current && current.kind !== 'paragraph' && !afterBlankLine) {
      // A line directly under a list item continues that item.
      const last = current.items.length - 1
      if (current.kind === 'numbered') {
        current.items[last] = { ...current.items[last], text: `${current.items[last].text}\n${line}` }
      } else {
        current.items[last] = `${current.items[last]}\n${line}`
      }
    } else if (current?.kind === 'paragraph') {
      current.text = `${current.text}\n${line}`
    } else {
      close()
      current = { kind: 'paragraph', text: line }
    }
    afterBlankLine = false
  }

  close()
  return blocks
}
