import { useCallback, useEffect, useRef, useState } from 'react'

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

/** Read out only when reachability changes, never on an ordinary page load. */
export const SERVER_UNREACHABLE_ANNOUNCEMENT = 'The SafeLanka AI server cannot be reached right now.'
export const SERVER_REACHABLE_AGAIN_ANNOUNCEMENT = 'The SafeLanka AI server can be reached again.'

/**
 * Shows whether the backend answers GET /health (liveness only: it says
 * nothing about the knowledge base or the AI service).
 *
 * Checked when the app loads, when the window regains focus and when the
 * browser comes back online; a browser "offline" event marks it unavailable at
 * once. There is no polling, and only one check runs at a time.
 *
 * The visible text is not a live region, so "Server online" is not read out on
 * every page load. A hidden announcer speaks only when the server becomes
 * unreachable, or reachable again after that.
 */
export function ApiStatus() {
  const [status, setStatus] = useState<Status>('checking')
  const [announcement, setAnnouncement] = useState('')
  const statusRef = useRef<Status>('checking')
  const controllerRef = useRef<AbortController | null>(null)

  const update = useCallback((next: Status) => {
    const previous = statusRef.current
    statusRef.current = next
    setStatus(next)
    if (next === 'offline' && previous !== 'offline') setAnnouncement(SERVER_UNREACHABLE_ANNOUNCEMENT)
    else if (next === 'online' && previous === 'offline') setAnnouncement(SERVER_REACHABLE_AGAIN_ANNOUNCEMENT)
  }, [])

  const check = useCallback(() => {
    // One check at a time: a focus or "online" event during a check does not start another.
    if (controllerRef.current) return
    const controller = new AbortController()
    controllerRef.current = controller
    getHealth(controller.signal)
      .then(() => {
        if (!controller.signal.aborted) update('online')
      })
      // Any failure just means "unavailable"; its details are never shown.
      .catch(() => {
        if (!controller.signal.aborted) update('offline')
      })
      .finally(() => {
        if (controllerRef.current === controller) controllerRef.current = null
      })
  }, [update])

  useEffect(() => {
    check()
    const markOffline = () => update('offline')
    window.addEventListener('focus', check)
    window.addEventListener('online', check)
    window.addEventListener('offline', markOffline)
    return () => {
      window.removeEventListener('focus', check)
      window.removeEventListener('online', check)
      window.removeEventListener('offline', markOffline)
      controllerRef.current?.abort()
      controllerRef.current = null
    }
  }, [check, update])

  return (
    <span className="inline-flex items-center gap-2 text-xs font-medium text-slate-600" data-testid="server-status">
      <span aria-hidden="true" className={cn('size-2 rounded-full', DOT_CLASSES[status])} />
      {LABELS[status]}
      <span role="status" className="sr-only" data-testid="server-announcer">
        {announcement}
      </span>
    </span>
  )
}
