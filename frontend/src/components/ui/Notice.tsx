import type { ReactNode } from 'react'
import { CircleAlert, CircleCheck, Info, Siren, TriangleAlert, type LucideIcon } from 'lucide-react'

import { cn } from '../../lib/cn'

type NoticeTone = 'info' | 'warning' | 'error' | 'success' | 'emergency' | 'quiet'

const TONES: Record<NoticeTone, { icon: LucideIcon; classes: string }> = {
  info: { icon: Info, classes: 'border-info-line bg-info-soft text-info-ink' },
  warning: { icon: TriangleAlert, classes: 'border-warn-line bg-warn-soft text-warn-ink' },
  error: { icon: CircleAlert, classes: 'border-danger-line bg-danger-soft text-danger-ink' },
  success: { icon: CircleCheck, classes: 'border-ok-line bg-ok-soft text-ok-ink' },
  // What to do in an emergency: always the same look, and not an error.
  emergency: { icon: Siren, classes: 'border-danger-line border-l-4 border-l-danger bg-surface text-ink [&>svg]:text-danger' },
  // Standing information that must be readable but should not compete with the page.
  quiet: { icon: Info, classes: 'border-line bg-sunken text-soft' },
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
