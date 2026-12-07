import { useCallback, useEffect, useRef, useState } from 'react'

import { toApiError, type ApiError } from '../api/errors'
import { searchKnowledgeBase } from '../api/search'
import type { SearchResponse } from '../api/types'

/** Where the current search is in its round trip to POST /api/search. */
export type SearchState =
  | { phase: 'idle' }
  | { phase: 'loading'; query: string; topK: number }
  | { phase: 'success'; query: string; topK: number; response: SearchResponse }
  | { phase: 'error'; query: string; topK: number; error: ApiError }
  /** The user stopped the search; not an error. */
  | { phase: 'cancelled' }

/**
 * Run knowledge-base searches one at a time.
 *
 * A second `search` while one is running is ignored, `cancel` aborts it, and
 * leaving the page aborts it too. Results of an aborted search are never shown.
 */
export function useSearch() {
  const [state, setState] = useState<SearchState>({ phase: 'idle' })
  const controllerRef = useRef<AbortController | null>(null)

  useEffect(() => {
    return () => {
      controllerRef.current?.abort()
      controllerRef.current = null
    }
  }, [])

  const search = useCallback(async (query: string, topK: number) => {
    // A ref, not state: updated synchronously, so a double submit cannot start two searches.
    if (controllerRef.current) return

    const controller = new AbortController()
    controllerRef.current = controller
    setState({ phase: 'loading', query, topK })

    try {
      const response = await searchKnowledgeBase({ query, top_k: topK }, controller.signal)
      if (!controller.signal.aborted) {
        setState({ phase: 'success', query, topK, response })
      }
    } catch (error) {
      // Aborted by cancel() (which already updated the state) or by leaving the page.
      if (controller.signal.aborted) return
      const apiError = toApiError(error, 'knowledge-base')
      setState(apiError.kind === 'cancelled' ? { phase: 'cancelled' } : { phase: 'error', query, topK, error: apiError })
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

  return { state, search, cancel, isLoading: state.phase === 'loading' }
}
