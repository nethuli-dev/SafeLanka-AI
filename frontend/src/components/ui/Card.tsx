import type { HTMLAttributes } from 'react'

import { cn } from '../../lib/cn'

/** A white surface with a subtle border and shadow, used to group related content. */
export function Card({ className, ...props }: HTMLAttributes<HTMLElement>) {
  return (
    <section
      className={cn('rounded-card border border-slate-200/80 bg-white p-5 shadow-card sm:p-6', className)}
      {...props}
    />
  )
}
