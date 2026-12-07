import { useCallback, useEffect, useRef, useState } from 'react'

import { askQuestion } from '../api/ask'
import { toApiError, type ApiError } from '../api/errors'
import type { AskResponse } from '../api/types'

/** Where the current question is in its round trip to POST /api/ask. */
export type AskState =
  | { phase: 'idle' }
  | { phase: 'loading'; question: string }
  | { phase: 'success'; question: string; response: AskResponse }
  | { phase: 'error'; question: string; error: ApiError }
  /** The user stopped the request; not an error. */
  | { phase: 'cancelled' }

/**
 * Send questions to the backend one at a time.
 *
 * Only one request runs at once (a second `ask` while one is running is
 * ignored), `cancel` aborts it, and leaving the page aborts it too. Results of
 * an aborted request are never shown.
 */
export function useAskQuestion() {
  const [state, setState] = useState<AskState>({ phase: 'idle' })
  const controllerRef = useRef<AbortController | null>(null)

  useEffect(() => {
    return () => {
      controllerRef.current?.abort()
      controllerRef.current = null
    }
  }, [])

  const ask = useCallback(async (question: string) => {
    // A ref, not state: it is updated synchronously, so a double click or a
    // second submit before the next render cannot start another request.
    if (controllerRef.current) return

    const controller = new AbortController()
    controllerRef.current = controller
    setState({ phase: 'loading', question })

    try {
      const response = await askQuestion({ question }, controller.signal)
      if (!controller.signal.aborted) {
        setState({ phase: 'success', question, response })
      }
    } catch (error) {
      // Aborted by cancel() (which already updated the state) or by leaving the page.
      if (controller.signal.aborted) return
      const apiError = toApiError(error)
      setState(apiError.kind === 'cancelled' ? { phase: 'cancelled' } : { phase: 'error', question, error: apiError })
    } finally {
      if (controllerRef.current === controller) {
        controllerRef.current = null
      }
    }
  }, [])

  const cancel = useCallback(() => {
    const controller = controllerRef.current
    if (!controller) return
    controllerRef.current = null
    controller.abort()
    setState({ phase: 'cancelled' })
  }, [])

  return { state, ask, cancel, isLoading: state.phase === 'loading' }
}
