import type { ReactNode } from 'react'

interface PageHeaderProps {
  title: string
  description?: ReactNode
}

export function PageHeader({ title, description }: PageHeaderProps) {
  return (
    <header className="mb-6 sm:mb-8">
      {/* tabIndex -1: focus moves here after a page change (usePageChangeFocus), but it is not a tab stop. */}
      <h1 tabIndex={-1} className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
        {title}
      </h1>
      {description && <p className="mt-2 max-w-3xl text-base text-slate-600">{description}</p>}
    </header>
  )
}
