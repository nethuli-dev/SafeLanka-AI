import { useCallback, useEffect, useRef, useState } from 'react'

import { getHealth } from '../../api/health'
import { en } from '../../i18n/messages/en'
import { useI18n } from '../../i18n/useI18n'
import { cn } from '../../lib/cn'

type Status = 'checking' | 'online' | 'offline'

/** What the hidden announcer says; kept as a kind, so it follows a language change. */
type Announcement = 'unreachable' | 'reachableAgain' | null

const DOT_CLASSES: Record<Status, string> = {
  checking: 'bg-slate-400',
  online: 'bg-emerald-500',
  offline: 'bg-red-500',
}

/** Read out only when reachability changes, never on an ordinary page load (English texts). */
export const SERVER_UNREACHABLE_ANNOUNCEMENT = en.serverStatus.unreachable
export const SERVER_REACHABLE_AGAIN_ANNOUNCEMENT = en.serverStatus.reachableAgain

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
  const [announcement, setAnnouncement] = useState<Announcement>(null)
  const { messages } = useI18n()
  const statusRef = useRef<Status>('checking')
  const controllerRef = useRef<AbortController | null>(null)

  const update = useCallback((next: Status) => {
    const previous = statusRef.current
    statusRef.current = next
    setStatus(next)
    if (next === 'offline' && previous !== 'offline') setAnnouncement('unreachable')
    else if (next === 'online' && previous === 'offline') setAnnouncement('reachableAgain')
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
    <span className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/5 px-2.5 py-1 text-xs font-medium text-slate-300" data-testid="server-status">
      <span aria-hidden="true" className={cn('size-2 rounded-full', DOT_CLASSES[status])} />
      {messages.serverStatus[status]}
      <span role="status" className="sr-only" data-testid="server-announcer">
        {announcement && messages.serverStatus[announcement]}
      </span>
    </span>
  )
}
