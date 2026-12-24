import type { ReactNode } from 'react'

import { useI18n } from '../../i18n/useI18n'
import { splitCitations } from '../../lib/citations'
import { formatAnswer } from '../../lib/formatAnswer'

export interface CitationLinks {
  /** Source IDs whose [n] references may become links (verified by the backend). */
  linkable: ReadonlySet<number>
  /** Render one verified [n] reference; `text` is its exact text, e.g. "[2]". */
  render: (sourceId: number, text: string, key: string) => ReactNode
}

/** The text with verified [n] references replaced by links; all other text unchanged. */
function withCitations(text: string, citations: CitationLinks | undefined, keyPrefix: string): ReactNode {
  if (!citations) return text
  return splitCitations(text, citations.linkable).map((segment, index) =>
    typeof segment === 'string' ? segment : citations.render(segment.sourceId, segment.text, `${keyPrefix}-${index}`),
  )
}

/**
 * Render a plain-text answer as paragraphs and lists.
 *
 * Text is always passed to React as text (never as HTML), so anything that
 * looks like markup in the answer is shown literally. With `citations`, only
 * verified [n] references become links; every other character is kept as is.
 */
export function FormattedAnswer({ text, citations }: { text: string; citations?: CitationLinks }) {
  const { messages } = useI18n()
  const blocks = formatAnswer(text)

  if (blocks.length === 0) {
    return <p className="text-slate-600">{messages.answer.empty}</p>
  }

  return (
    <div className="max-w-prose space-y-4 text-base leading-7 text-slate-900">
      {blocks.map((block, index) => {
        switch (block.kind) {
          case 'paragraph':
            return (
              <p key={index} className="whitespace-pre-line break-words">
                {withCitations(block.text, citations, `p${index}`)}
              </p>
            )
          case 'numbered':
            return (
              <ol key={index} className="list-decimal space-y-2 pl-6 marker:font-semibold marker:text-brand-800">
                {block.items.map((item, itemIndex) => (
                  // `value` keeps the numbers exactly as written in the answer.
                  <li key={itemIndex} value={item.number} className="whitespace-pre-line break-words pl-1">
                    {withCitations(item.text, citations, `n${index}-${itemIndex}`)}
                  </li>
                ))}
              </ol>
            )
          case 'bulleted':
            return (
              <ul key={index} className="list-disc space-y-2 pl-6 marker:text-brand-700">
                {block.items.map((item, itemIndex) => (
                  <li key={itemIndex} className="whitespace-pre-line break-words pl-1">
                    {withCitations(item, citations, `b${index}-${itemIndex}`)}
                  </li>
                ))}
              </ul>
            )
        }
      })}
    </div>
  )
}
