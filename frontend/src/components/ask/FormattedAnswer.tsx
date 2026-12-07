import { formatAnswer } from '../../lib/formatAnswer'

/**
 * Render a plain-text answer as paragraphs and lists.
 *
 * Text is always passed to React as text (never as HTML), so anything that
 * looks like markup in the answer is shown literally.
 */
export function FormattedAnswer({ text }: { text: string }) {
  const blocks = formatAnswer(text)

  if (blocks.length === 0) {
    return <p className="text-slate-600">The answer was empty.</p>
  }

  return (
    <div className="max-w-prose space-y-4 text-base leading-7 text-slate-900">
      {blocks.map((block, index) => {
        switch (block.kind) {
          case 'paragraph':
            return (
              <p key={index} className="whitespace-pre-line break-words">
                {block.text}
              </p>
            )
          case 'numbered':
            return (
              <ol key={index} className="list-decimal space-y-2 pl-6 marker:font-semibold marker:text-brand-800">
                {block.items.map((item, itemIndex) => (
                  // `value` keeps the numbers exactly as written in the answer.
                  <li key={itemIndex} value={item.number} className="whitespace-pre-line break-words pl-1">
                    {item.text}
                  </li>
                ))}
              </ol>
            )
          case 'bulleted':
            return (
              <ul key={index} className="list-disc space-y-2 pl-6 marker:text-brand-700">
                {block.items.map((item, itemIndex) => (
                  <li key={itemIndex} className="whitespace-pre-line break-words pl-1">
                    {item}
                  </li>
                ))}
              </ul>
            )
        }
      })}
    </div>
  )
}
