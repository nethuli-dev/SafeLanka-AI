import { act, renderHook, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { askQuestion } from '../api/ask'
import { toApiError } from '../api/errors'
import type { AskResponse } from '../api/types'
import { cancelFailure } from '../test/axiosErrors'
import { useAskQuestion } from './useAskQuestion'

vi.mock('../api/ask', () => ({ askQuestion: vi.fn() }))
const askQuestionMock = vi.mocked(askQuestion)

const RESPONSE: AskResponse = {
  answer: 'Test answer [1].',
  status: 'answered',
  sources: [],
  source_ids: [1],
  model: 'test-model',
  citation_status: 'valid',
  cited_source_ids: [1],
  invalid_citations: [],
}

function pendingUntilAborted() {
  askQuestionMock.mockImplementation(
    (_request, signal) =>
      new Promise((_resolve, reject) => {
        signal?.addEventListener('abort', () => reject(toApiError(cancelFailure())))
      }),
  )
}

beforeEach(() => {
  askQuestionMock.mockReset()
})

describe('useAskQuestion', () => {
  it('ignores a second ask started before the next render', async () => {
    let resolve!: (value: AskResponse) => void
    askQuestionMock.mockReturnValue(new Promise((res) => (resolve = res)))
    const { result } = renderHook(() => useAskQuestion())

    // Both calls run in the same act, before React re-renders with isLoading:
    // only the hook's synchronous guard can stop the second one.
    act(() => {
      void result.current.ask('First question?')
      void result.current.ask('Second question?')
    })

    expect(askQuestionMock).toHaveBeenCalledOnce()
    expect(askQuestionMock).toHaveBeenCalledWith({ question: 'First question?' }, expect.any(AbortSignal))
    expect(result.current.state).toEqual({ phase: 'loading', question: 'First question?' })

    await act(async () => resolve(RESPONSE))
    expect(result.current.state).toEqual({ phase: 'success', question: 'First question?', response: RESPONSE })
    expect(result.current.isLoading).toBe(false)
  })

  it('allows a new request once the previous one has finished', async () => {
    askQuestionMock.mockResolvedValue(RESPONSE)
    const { result } = renderHook(() => useAskQuestion())

    await act(() => result.current.ask('One?'))
    await act(() => result.current.ask('Two?'))

    expect(askQuestionMock).toHaveBeenCalledTimes(2)
  })

  it('cancel aborts the request and reports a cancellation, not an error', async () => {
    pendingUntilAborted()
    const { result } = renderHook(() => useAskQuestion())

    act(() => void result.current.ask('Flood?'))
    const signal = askQuestionMock.mock.lastCall![1]!
    act(() => result.current.cancel())

    expect(signal.aborted).toBe(true)
    await waitFor(() => expect(result.current.state).toEqual({ phase: 'cancelled' }))
  })

  it('cancel with no request running does nothing', () => {
    const { result } = renderHook(() => useAskQuestion())
    act(() => result.current.cancel())
    expect(result.current.state).toEqual({ phase: 'idle' })
  })

  it('a request started after cancelling is not overwritten by the cancelled one', async () => {
    let resolveFirst!: (value: AskResponse) => void
    askQuestionMock.mockReturnValueOnce(new Promise((res) => (resolveFirst = res)))
    const { result } = renderHook(() => useAskQuestion())

    act(() => void result.current.ask('First?'))
    act(() => result.current.cancel())

    let resolveSecond!: (value: AskResponse) => void
    askQuestionMock.mockReturnValueOnce(new Promise((res) => (resolveSecond = res)))
    act(() => void result.current.ask('Second?'))

    // The cancelled request answers late: it must not replace the running one.
    await act(async () => resolveFirst({ ...RESPONSE, answer: 'Late answer to the first question.' }))
    expect(result.current.state).toEqual({ phase: 'loading', question: 'Second?' })

    await act(async () => resolveSecond(RESPONSE))
    expect(result.current.state).toEqual({ phase: 'success', question: 'Second?', response: RESPONSE })
  })

  it('aborts the running request on unmount and never updates state afterwards', async () => {
    let resolve!: (value: AskResponse) => void
    askQuestionMock.mockReturnValue(new Promise((res) => (resolve = res)))
    const consoleError = vi.spyOn(console, 'error')
    const { result, unmount } = renderHook(() => useAskQuestion())

    act(() => void result.current.ask('Flood?'))
    const signal = askQuestionMock.mock.lastCall![1]!
    unmount()

    expect(signal.aborted).toBe(true)
    await act(async () => resolve(RESPONSE))
    expect(result.current.state).toEqual({ phase: 'loading', question: 'Flood?' })
    expect(consoleError).not.toHaveBeenCalled()
  })
})
