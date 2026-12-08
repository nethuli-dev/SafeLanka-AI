import type { AxiosRequestConfig } from 'axios'
import { describe, expect, it, vi } from 'vitest'

import { httpFailure, timeoutFailure } from '../test/axiosErrors'
import { apiClient } from './client'
import { UPLOAD_TIMEOUT_MS, uploadDocument, uploadFraction } from './documents'
import { KNOWLEDGE_BASE_UNAVAILABLE_MESSAGE } from './errors'
import type { DocumentUploadResponse } from './types'

const RESPONSE: DocumentUploadResponse = {
  message: 'PDF processed and stored successfully.',
  document_id: 'test-document-id',
  filename: 'test.pdf',
  file_hash: 'test-hash',
  total_pages: 3,
  total_chunks: 7,
  stored_vectors: 7,
}

const pdf = () => new File(['%PDF-1.4 test'], 'test.pdf', { type: 'application/pdf' })

describe('uploadDocument', () => {
  it('posts multipart form data with the field "file", a 5-minute timeout and the signal', async () => {
    const request = vi.spyOn(apiClient, 'request').mockResolvedValue({ data: RESPONSE })
    const controller = new AbortController()
    const file = pdf()

    await expect(uploadDocument(file, { signal: controller.signal })).resolves.toEqual(RESPONSE)

    expect(request).toHaveBeenCalledOnce()
    const config = request.mock.calls[0][0] as AxiosRequestConfig
    expect(config).toMatchObject({ method: 'POST', url: '/api/documents/upload', signal: controller.signal })
    expect(config.timeout).toBe(300_000)
    expect(UPLOAD_TIMEOUT_MS).toBe(300_000)
    expect(config.data).toBeInstanceOf(FormData)
    const form = config.data as FormData
    expect([...form.keys()]).toEqual(['file'])
    const sent = form.get('file') as File
    expect(sent.name).toBe('test.pdf')
    expect(await sent.text()).toBe('%PDF-1.4 test')
    // No manual Content-Type: the browser adds the multipart boundary itself.
    expect(config.headers).toBeUndefined()
  })

  it('reports upload progress as a fraction of bytes sent', async () => {
    const request = vi.spyOn(apiClient, 'request').mockResolvedValue({ data: RESPONSE })
    const onProgress = vi.fn()

    await uploadDocument(pdf(), { onProgress })
    const config = request.mock.calls[0][0] as AxiosRequestConfig
    config.onUploadProgress!({ loaded: 25, total: 100, bytes: 25, lengthComputable: true })
    config.onUploadProgress!({ loaded: 100, total: 100, bytes: 75, lengthComputable: true })
    config.onUploadProgress!({ loaded: 50, total: undefined, bytes: 50, lengthComputable: false })

    expect(onProgress.mock.calls).toEqual([[0.25], [1], [null]])
  })

  it('sets no progress handler when none is wanted', async () => {
    const request = vi.spyOn(apiClient, 'request').mockResolvedValue({ data: RESPONSE })
    await uploadDocument(pdf())
    expect((request.mock.calls[0][0] as AxiosRequestConfig).onUploadProgress).toBeUndefined()
  })

  it('shows the backend message for a duplicate and names the knowledge base for a 503', async () => {
    vi.spyOn(apiClient, 'request').mockRejectedValueOnce(
      httpFailure(409, { detail: 'Duplicate document: this PDF has already been uploaded.' }),
    )
    await expect(uploadDocument(pdf())).rejects.toMatchObject({
      status: 409,
      message: 'Duplicate document: this PDF has already been uploaded.',
    })

    vi.spyOn(apiClient, 'request').mockRejectedValueOnce(
      httpFailure(503, { detail: 'The knowledge base is temporarily unavailable.' }),
    )
    await expect(uploadDocument(pdf())).rejects.toMatchObject({ status: 503, message: KNOWLEDGE_BASE_UNAVAILABLE_MESSAGE })
  })

  it('reports a timeout as a timeout', async () => {
    vi.spyOn(apiClient, 'request').mockRejectedValue(timeoutFailure())
    await expect(uploadDocument(pdf())).rejects.toMatchObject({ kind: 'timeout' })
  })
})

describe('uploadDocument gateway errors', () => {
  it.each([502, 503, 504])('reports HTTP %i as the knowledge base being unavailable', async (status) => {
    vi.spyOn(apiClient, 'request').mockRejectedValue(httpFailure(status, '<html>upstream 10.0.0.12 error</html>'))
    await expect(uploadDocument(pdf())).rejects.toMatchObject({ status, message: KNOWLEDGE_BASE_UNAVAILABLE_MESSAGE })
  })
})

describe('uploadFraction', () => {
  it('clamps to 0..1 and returns null when the total is unknown', () => {
    expect(uploadFraction({ loaded: 0, total: 10 })).toBe(0)
    expect(uploadFraction({ loaded: 5, total: 10 })).toBe(0.5)
    expect(uploadFraction({ loaded: 12, total: 10 })).toBe(1)
    expect(uploadFraction({ loaded: 5, total: 0 })).toBeNull()
    expect(uploadFraction({ loaded: 5, total: undefined })).toBeNull()
  })
})
