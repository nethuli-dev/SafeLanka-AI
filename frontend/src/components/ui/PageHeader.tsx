import type { ReactNode } from 'react'

interface PageHeaderProps {
  title: string
  description?: ReactNode
  /** A short line above the title, such as the product's description. */
  eyebrow?: ReactNode
}

/** The top of a page: its h1 and one or two sentences about it. */
export function PageHeader({ title, description, eyebrow }: PageHeaderProps) {
  return (
    <header className="mb-6 sm:mb-8">
      {eyebrow && (
        <p className="mb-2 text-sm text-soft">{eyebrow}</p>
      )}
      {/* tabIndex -1: focus moves here after a page change (usePageChangeFocus), but it is not a tab stop. */}
      <h1 tabIndex={-1} className="text-2xl font-semibold tracking-tight text-ink outline-none sm:text-3xl">
        {title}
      </h1>
      {description && <p className="mt-2 max-w-prose text-soft">{description}</p>}
    </header>
  )
}
