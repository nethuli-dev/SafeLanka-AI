import { useCallback, useEffect, useRef, useState } from 'react'
import { CircleAlert, CircleCheck, CircleDashed, type LucideIcon } from 'lucide-react'

import { getHealth } from '../../api/health'
import { en } from '../../i18n/messages/en'
import { useI18n } from '../../i18n/useI18n'
import { cn } from '../../lib/cn'

type Status = 'checking' | 'online' | 'offline'

/** What the hidden announcer says; kept as a kind, so it follows a language change. */
type Announcement = 'unreachable' | 'reachableAgain' | null

/** A different shape for each state: on phones the text is only for screen readers. */
const LOOKS: Record<Status, { icon: LucideIcon; classes: string }> = {
  checking: { icon: CircleDashed, classes: 'text-soft' },
  online: { icon: CircleCheck, classes: 'text-ok-ink' },
  offline: { icon: CircleAlert, classes: 'text-danger' },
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

  const { icon: Icon, classes } = LOOKS[status]
  return (
    <span className={cn('relative inline-flex items-center gap-1.5 text-sm', classes)} data-testid="server-status">
      <Icon aria-hidden="true" className="size-4 shrink-0" />
      <span className="sr-only sm:not-sr-only">{messages.serverStatus[status]}</span>
      <span role="status" className="sr-only" data-testid="server-announcer">
        {announcement && messages.serverStatus[announcement]}
      </span>
    </span>
  )
}
