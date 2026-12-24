import type { AxiosProgressEvent } from 'axios'

import { apiRequest } from './client'
import { parseUploadResponse } from './responses'
import type { DocumentUploadResponse } from './types'

/**
 * Uploading up to 15 MB and then reading, splitting and embedding up to 300
 * pages can take minutes, so uploads get 5 minutes instead of the default.
 */
export const UPLOAD_TIMEOUT_MS = 300_000

export interface UploadOptions {
  signal?: AbortSignal
  /**
   * Bytes sent so far, as a fraction from 0 to 1, or null when the browser
   * does not know the total. It covers the upload only: the server reports no
   * progress while it processes the document.
   */
  onProgress?: (fraction: number | null) => void
}

/** Progress of the upload itself, or null when the total size is unknown. */
export function uploadFraction(event: Pick<AxiosProgressEvent, 'loaded' | 'total'>): number | null {
  if (!event.total || event.total <= 0) return null
  return Math.min(Math.max(event.loaded / event.total, 0), 1)
}

/** POST /api/documents/upload – add a PDF to the knowledge base (multipart field "file"). */
export async function uploadDocument(file: File, { signal, onProgress }: UploadOptions = {}): Promise<DocumentUploadResponse> {
  const form = new FormData()
  form.append('file', file, file.name)
  const body = await apiRequest<unknown>(
    {
      method: 'POST',
      url: '/api/documents/upload',
      data: form,
      signal,
      timeout: UPLOAD_TIMEOUT_MS,
      onUploadProgress: onProgress ? (event) => onProgress(uploadFraction(event)) : undefined,
    },
    'knowledge-base',
  )
  return parseUploadResponse(body)
}
