import type { HTMLAttributes } from 'react'

import { cn } from '../../lib/cn'

/** A raised surface with a subtle border, used to group related content. */
export function Card({ className, ...props }: HTMLAttributes<HTMLElement>) {
  return (
    <section
      className={cn('rounded-card border border-line bg-surface p-5 sm:p-6', className)}
      {...props}
    />
  )
}
