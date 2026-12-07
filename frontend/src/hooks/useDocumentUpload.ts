import { useCallback, useEffect, useRef, useState } from 'react'

import { uploadDocument } from '../api/documents'
import { toApiError, type ApiError } from '../api/errors'
import type { DocumentUploadResponse } from '../api/types'

/**
 * "uploading": bytes are being sent (progress is known when the browser reports it).
 * "processing": every byte was sent; the server is reading, splitting and storing
 * the document. The server reports no progress for this step.
 */
export type UploadStage = 'uploading' | 'processing'

export type UploadState =
  | { phase: 'idle' }
  | { phase: 'uploading'; file: File; progress: number | null }
  | { phase: 'processing'; file: File }
  | { phase: 'success'; file: File; response: DocumentUploadResponse }
  | { phase: 'error'; file: File; error: ApiError; stage: UploadStage }
  /** Stopped by the user. After "processing" began, the server may still store the document. */
  | { phase: 'cancelled'; file: File; stage: UploadStage }

/**
 * Upload one PDF at a time, with upload progress.
 *
 * Never retries on its own: a failed or timed-out upload is retried only when
 * the user asks, because the server may already have stored the document.
 */
export function useDocumentUpload() {
  const [state, setState] = useState<UploadState>({ phase: 'idle' })
  const controllerRef = useRef<AbortController | null>(null)
  const stageRef = useRef<UploadStage>('uploading')

  useEffect(() => {
    return () => {
      controllerRef.current?.abort()
      controllerRef.current = null
    }
  }, [])

  const upload = useCallback(async (file: File) => {
    if (controllerRef.current) return

    const controller = new AbortController()
    controllerRef.current = controller
    stageRef.current = 'uploading'
    setState({ phase: 'uploading', file, progress: 0 })

    const onProgress = (fraction: number | null) => {
      if (controller.signal.aborted || controllerRef.current !== controller) return
      if (fraction !== null && fraction >= 1) {
        stageRef.current = 'processing'
        setState({ phase: 'processing', file })
      } else if (stageRef.current === 'uploading') {
        setState({ phase: 'uploading', file, progress: fraction })
      }
    }

    try {
      const response = await uploadDocument(file, { signal: controller.signal, onProgress })
      if (!controller.signal.aborted) {
        setState({ phase: 'success', file, response })
      }
    } catch (error) {
      if (controller.signal.aborted) return
      const apiError = toApiError(error, 'knowledge-base')
      const stage = stageRef.current
      setState(
        apiError.kind === 'cancelled'
          ? { phase: 'cancelled', file, stage }
          : { phase: 'error', file, error: apiError, stage },
      )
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
    setState((current) =>
      current.phase === 'uploading' || current.phase === 'processing'
        ? { phase: 'cancelled', file: current.file, stage: stageRef.current }
        : current,
    )
  }, [])

  /** Clear a finished result, e.g. when another file is chosen. Ignored while uploading. */
  const reset = useCallback(() => {
    if (controllerRef.current) return
    setState({ phase: 'idle' })
  }, [])

  const busy = state.phase === 'uploading' || state.phase === 'processing'
  return { state, upload, cancel, reset, busy }
}
