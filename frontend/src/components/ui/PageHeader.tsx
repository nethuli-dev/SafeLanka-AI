import type { ReactNode } from 'react'

interface PageHeaderProps {
  title: string
  description?: ReactNode
  /** A short line above the title, such as the product's description. */
  eyebrow?: ReactNode
}

/** The page's navy banner, with its h1. */
export function PageHeader({ title, description, eyebrow }: PageHeaderProps) {
  return (
    <header className="on-dark hero-surface mb-6 overflow-hidden rounded-card px-5 py-7 text-white shadow-card sm:mb-8 sm:px-8 sm:py-9">
      {eyebrow && (
        <p className="mb-3 inline-block rounded-lg border border-cyan-300/30 bg-cyan-300/10 px-3 py-1 text-xs font-semibold text-cyan-100 sm:text-sm">
          {eyebrow}
        </p>
      )}
      {/* tabIndex -1: focus moves here after a page change (usePageChangeFocus), but it is not a tab stop. */}
      <h1 tabIndex={-1} className="text-2xl font-bold tracking-tight text-white sm:text-3xl lg:text-4xl">
        {title}
      </h1>
      {description && <p className="mt-3 max-w-3xl text-base text-slate-300">{description}</p>}
    </header>
  )
}
