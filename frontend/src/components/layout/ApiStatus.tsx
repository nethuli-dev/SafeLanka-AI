import { useEffect, useState } from 'react'

import { getHealth } from '../../api/health'
import { cn } from '../../lib/cn'

type Status = 'checking' | 'online' | 'offline'

const LABELS: Record<Status, string> = {
  checking: 'Checking server…',
  online: 'Server online',
  offline: 'Server unavailable',
}

const DOT_CLASSES: Record<Status, string> = {
  checking: 'bg-slate-400',
  online: 'bg-emerald-500',
  offline: 'bg-red-500',
}

/** Shows whether the backend answers GET /health (liveness only). */
export function ApiStatus() {
  const [status, setStatus] = useState<Status>('checking')

  useEffect(() => {
    const controller = new AbortController()
    getHealth(controller.signal)
      .then(() => setStatus('online'))
      .catch(() => {
        if (!controller.signal.aborted) setStatus('offline')
      })
    return () => controller.abort()
  }, [])

  return (
    <span role="status" className="inline-flex items-center gap-2 text-xs font-medium text-slate-600">
      <span aria-hidden="true" className={cn('size-2 rounded-full', DOT_CLASSES[status])} />
      {LABELS[status]}
    </span>
  )
}
