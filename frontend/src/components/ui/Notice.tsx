import type { ReactNode } from 'react'
import { CircleAlert, CircleCheck, Info, TriangleAlert, type LucideIcon } from 'lucide-react'

import { cn } from '../../lib/cn'

type NoticeTone = 'info' | 'warning' | 'error' | 'success'

const TONES: Record<NoticeTone, { icon: LucideIcon; classes: string }> = {
  info: { icon: Info, classes: 'border-brand-200 bg-brand-50 text-brand-900' },
  warning: { icon: TriangleAlert, classes: 'border-amber-300 bg-amber-50 text-amber-950' },
  error: { icon: CircleAlert, classes: 'border-red-300 bg-red-50 text-red-900' },
  success: { icon: CircleCheck, classes: 'border-emerald-300 bg-emerald-50 text-emerald-950' },
}

interface NoticeProps {
  tone?: NoticeTone
  title?: string
  children: ReactNode
  className?: string
  /**
   * Whether screen readers announce the notice when it appears (errors as an
   * alert, others as a status). Set false when a separate live region already
   * announces the change, to avoid announcing it twice.
   */
  announce?: boolean
}

/** An inline message box. Errors are announced to screen readers immediately. */
export function Notice({ tone = 'info', title, children, className, announce = true }: NoticeProps) {
  const { icon: Icon, classes } = TONES[tone]

  return (
    <div
      role={announce ? (tone === 'error' ? 'alert' : 'status') : undefined}
      className={cn('flex gap-3 rounded-lg border p-4 text-sm', classes, className)}
    >
      <Icon aria-hidden="true" className="mt-0.5 size-5 shrink-0" />
      <div className="space-y-1">
        {title && <p className="font-semibold">{title}</p>}
        <div>{children}</div>
      </div>
    </div>
  )
}
