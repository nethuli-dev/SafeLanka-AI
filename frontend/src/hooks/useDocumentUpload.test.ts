import { act, renderHook } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { uploadDocument, type UploadOptions } from '../api/documents'
import { toApiError } from '../api/errors'
import type { DocumentUploadResponse } from '../api/types'
import { cancelFailure, timeoutFailure } from '../test/axiosErrors'
import { useDocumentUpload } from './useDocumentUpload'

vi.mock('../api/documents', () => ({ uploadDocument: vi.fn() }))
const uploadMock = vi.mocked(uploadDocument)

const RESPONSE: DocumentUploadResponse = {
  message: 'PDF processed and stored successfully.',
  document_id: 'test-document-id',
  filename: 'test.pdf',
  file_hash: 'test-hash',
  total_pages: 2,
  total_chunks: 5,
  stored_vectors: 5,
}
const pdf = () => new File(['%PDF-1.4'], 'test.pdf', { type: 'application/pdf' })

/** A pending upload whose progress, result and abort the test controls. */
function controlledUpload() {
  let options!: UploadOptions
  let resolve!: (value: DocumentUploadResponse) => void
  let reject!: (reason: unknown) => void
  uploadMock.mockImplementation((_file, opts) => {
    options = opts ?? {}
    return new Promise((res, rej) => {
      resolve = res
      reject = rej
      opts?.signal?.addEventListener('abort', () => rej(toApiError(cancelFailure(), 'knowledge-base')))
    })
  })
  return {
    progress: (fraction: number | null) => act(() => options.onProgress?.(fraction)),
    resolve: (value: DocumentUploadResponse) => act(async () => resolve(value)),
    reject: (reason: unknown) => act(async () => reject(reason)),
    signal: () => options.signal!,
  }
}

beforeEach(() => {
  uploadMock.mockReset()
})

describe('useDocumentUpload', () => {
  it('moves from uploading (with real progress) to processing, then success', async () => {
    const upload = controlledUpload()
    const { result } = renderHook(() => useDocumentUpload())
    const file = pdf()

    act(() => void result.current.upload(file))
    expect(result.current.state).toEqual({ phase: 'uploading', file, progress: 0 })
    expect(result.current.busy).toBe(true)

    upload.progress(0.4)
    expect(result.current.state).toEqual({ phase: 'uploading', file, progress: 0.4 })
    upload.progress(null)
    expect(result.current.state).toEqual({ phase: 'uploading', file, progress: null })
    upload.progress(1)
    expect(result.current.state).toEqual({ phase: 'processing', file })

    // A late progress event never moves it back to "uploading".
    upload.progress(0.9)
    expect(result.current.state).toEqual({ phase: 'processing', file })

    await upload.resolve(RESPONSE)
    expect(result.current.state).toEqual({ phase: 'success', file, response: RESPONSE })
    expect(result.current.busy).toBe(false)
  })

  it('records whether an error happened while uploading or while processing', async () => {
    let upload = controlledUpload()
    const { result } = renderHook(() => useDocumentUpload())

    act(() => void result.current.upload(pdf()))
    await upload.reject(toApiError(timeoutFailure(), 'knowledge-base'))
    expect(result.current.state).toMatchObject({ phase: 'error', stage: 'uploading', error: { kind: 'timeout' } })

    upload = controlledUpload()
    act(() => void result.current.upload(pdf()))
    upload.progress(1)
    await upload.reject(toApiError(timeoutFailure(), 'knowledge-base'))
    expect(result.current.state).toMatchObject({ phase: 'error', stage: 'processing', error: { kind: 'timeout' } })
  })

  it('never retries by itself', async () => {
    const upload = controlledUpload()
    const { result } = renderHook(() => useDocumentUpload())

    act(() => void result.current.upload(pdf()))
    await upload.reject(toApiError(timeoutFailure(), 'knowledge-base'))
    await act(async () => new Promise((resolve) => setTimeout(resolve, 20)))

    expect(uploadMock).toHaveBeenCalledOnce()
  })

  it('ignores a second upload while one is running', () => {
    controlledUpload()
    const { result } = renderHook(() => useDocumentUpload())

    act(() => {
      void result.current.upload(pdf())
      void result.current.upload(pdf())
    })
    expect(uploadMock).toHaveBeenCalledOnce()
  })

  it('cancel aborts, keeps the file and remembers the stage; later events are ignored', async () => {
    const upload = controlledUpload()
    const { result } = renderHook(() => useDocumentUpload())
    const file = pdf()

    act(() => void result.current.upload(file))
    upload.progress(1)
    act(() => result.current.cancel())

    expect(upload.signal().aborted).toBe(true)
    expect(result.current.state).toEqual({ phase: 'cancelled', file, stage: 'processing' })

    upload.progress(0.5)
    await upload.resolve(RESPONSE)
    expect(result.current.state).toEqual({ phase: 'cancelled', file, stage: 'processing' })
  })

  it('aborts the upload on unmount', () => {
    const upload = controlledUpload()
    const { result, unmount } = renderHook(() => useDocumentUpload())

    act(() => void result.current.upload(pdf()))
    unmount()
    expect(upload.signal().aborted).toBe(true)
  })

  it('reset clears a finished result but is ignored during an upload', async () => {
    const upload = controlledUpload()
    const { result } = renderHook(() => useDocumentUpload())

    act(() => void result.current.upload(pdf()))
    act(() => result.current.reset())
    expect(result.current.state.phase).toBe('uploading')

    await upload.resolve(RESPONSE)
    act(() => result.current.reset())
    expect(result.current.state).toEqual({ phase: 'idle' })
  })
})
