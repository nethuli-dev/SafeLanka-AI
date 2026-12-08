import { act, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { ApiError } from '../../api/errors'
import { getHealth } from '../../api/health'
import type { HealthResponse } from '../../api/types'
import { ApiStatus, SERVER_REACHABLE_AGAIN_ANNOUNCEMENT, SERVER_UNREACHABLE_ANNOUNCEMENT } from './ApiStatus'

// The health check is mocked: no request ever leaves the test.
vi.mock('../../api/health', () => ({ getHealth: vi.fn() }))
const healthMock = vi.mocked(getHealth)

const HEALTHY: HealthResponse = { status: 'healthy', application: 'SafeLanka AI' }
const unreachable = () => new ApiError('Cannot reach the SafeLanka AI server. Check your connection and try again.', 'network')

function deferred<T>() {
  let resolve!: (value: T) => void
  let reject!: (reason: unknown) => void
  const promise = new Promise<T>((res, rej) => {
    resolve = res
    reject = rej
  })
  return { promise, resolve, reject }
}

const visibleStatus = () => screen.getByTestId('server-status')
const announcer = () => screen.getByTestId('server-announcer')
const fire = (type: 'focus' | 'online' | 'offline') => act(() => void window.dispatchEvent(new Event(type)))

beforeEach(() => {
  healthMock.mockReset()
})

afterEach(() => {
  vi.useRealTimers()
})

describe('ApiStatus', () => {
  it('shows "Checking server…" while the first check runs, without announcing it', () => {
    healthMock.mockReturnValue(new Promise(() => {}))
    render(<ApiStatus />)
    expect(visibleStatus()).toHaveTextContent('Checking server…')
    expect(announcer()).toHaveTextContent(/^$/)
  })

  it('shows "Server online" when the server answers, and announces nothing', async () => {
    healthMock.mockResolvedValue(HEALTHY)
    render(<ApiStatus />)

    await waitFor(() => expect(visibleStatus()).toHaveTextContent('Server online'))
    expect(announcer()).toHaveTextContent(/^$/)
    expect(healthMock).toHaveBeenCalledOnce()
    // The visible text is not a live region, so it is not read out on every page load.
    expect(visibleStatus()).not.toHaveAttribute('role')
    expect(screen.getAllByRole('status')).toEqual([announcer()])
  })

  it('shows "Server unavailable" when the first check fails, and announces it once', async () => {
    healthMock.mockRejectedValue(unreachable())
    render(<ApiStatus />)

    await waitFor(() => expect(visibleStatus()).toHaveTextContent('Server unavailable'))
    expect(announcer()).toHaveTextContent(SERVER_UNREACHABLE_ANNOUNCEMENT)
  })

  it('never shows the details of a failed check', async () => {
    healthMock.mockRejectedValue(new Error('ECONNREFUSED 127.0.0.1:8000 Traceback qdrant:6333'))
    render(<ApiStatus />)

    await waitFor(() => expect(visibleStatus()).toHaveTextContent('Server unavailable'))
    expect(document.body).not.toHaveTextContent(/ECONNREFUSED|Traceback|qdrant|127\.0\.0\.1/)
  })

  it('checks again when the window regains focus, and announces the recovery', async () => {
    healthMock.mockRejectedValueOnce(unreachable()).mockResolvedValueOnce(HEALTHY)
    render(<ApiStatus />)
    await waitFor(() => expect(visibleStatus()).toHaveTextContent('Server unavailable'))

    fire('focus')

    await waitFor(() => expect(visibleStatus()).toHaveTextContent('Server online'))
    expect(announcer()).toHaveTextContent(SERVER_REACHABLE_AGAIN_ANNOUNCEMENT)
    expect(healthMock).toHaveBeenCalledTimes(2)
  })

  it('checks again when the browser comes back online', async () => {
    healthMock.mockRejectedValueOnce(unreachable()).mockResolvedValueOnce(HEALTHY)
    render(<ApiStatus />)
    await waitFor(() => expect(visibleStatus()).toHaveTextContent('Server unavailable'))

    fire('online')

    await waitFor(() => expect(visibleStatus()).toHaveTextContent('Server online'))
    expect(healthMock).toHaveBeenCalledTimes(2)
  })

  it('marks the server unavailable when the browser goes offline, without a request', async () => {
    healthMock.mockResolvedValue(HEALTHY)
    render(<ApiStatus />)
    await waitFor(() => expect(visibleStatus()).toHaveTextContent('Server online'))

    fire('offline')

    expect(visibleStatus()).toHaveTextContent('Server unavailable')
    expect(announcer()).toHaveTextContent(SERVER_UNREACHABLE_ANNOUNCEMENT)
    expect(healthMock).toHaveBeenCalledOnce()
  })

  it('keeps showing the last result during a re-check and does not announce a still-online server', async () => {
    healthMock.mockResolvedValueOnce(HEALTHY)
    render(<ApiStatus />)
    await waitFor(() => expect(visibleStatus()).toHaveTextContent('Server online'))

    const pending = deferred<HealthResponse>()
    healthMock.mockReturnValueOnce(pending.promise)
    fire('focus')
    expect(visibleStatus()).toHaveTextContent('Server online')

    await act(async () => pending.resolve(HEALTHY))
    expect(announcer()).toHaveTextContent(/^$/)
  })

  it('a check that keeps failing announces "unreachable" only once', async () => {
    healthMock.mockRejectedValue(unreachable())
    render(<ApiStatus />)
    await waitFor(() => expect(announcer()).toHaveTextContent(SERVER_UNREACHABLE_ANNOUNCEMENT))
    const region = announcer()

    fire('focus')
    await waitFor(() => expect(healthMock).toHaveBeenCalledTimes(2))
    await act(async () => {})
    // Same text, same element: nothing new for a screen reader to read.
    expect(announcer()).toBe(region)
    expect(region).toHaveTextContent(SERVER_UNREACHABLE_ANNOUNCEMENT)
  })

  it('runs only one check at a time', async () => {
    const pending = deferred<HealthResponse>()
    healthMock.mockReturnValueOnce(pending.promise)
    render(<ApiStatus />)

    fire('focus')
    fire('online')
    fire('focus')
    expect(healthMock).toHaveBeenCalledOnce()

    await act(async () => pending.resolve(HEALTHY))
    healthMock.mockResolvedValueOnce(HEALTHY)
    fire('focus')
    expect(healthMock).toHaveBeenCalledTimes(2)
  })

  it('does not poll', async () => {
    vi.useFakeTimers()
    const setIntervalSpy = vi.spyOn(globalThis, 'setInterval')
    healthMock.mockResolvedValue(HEALTHY)
    render(<ApiStatus />)
    await act(async () => {})

    await act(async () => vi.advanceTimersByTime(30 * 60 * 1000))

    expect(healthMock).toHaveBeenCalledOnce()
    expect(setIntervalSpy).not.toHaveBeenCalled()
  })

  it('removes its listeners and cancels a pending check when unmounted', async () => {
    const pending = deferred<HealthResponse>()
    healthMock.mockReturnValueOnce(pending.promise)
    const added = vi.spyOn(window, 'addEventListener')
    const removed = vi.spyOn(window, 'removeEventListener')
    const { unmount } = render(<ApiStatus />)
    const signal = healthMock.mock.calls[0][0]!

    unmount()

    expect(signal.aborted).toBe(true)
    for (const type of ['focus', 'online', 'offline']) {
      const handler = added.mock.calls.find(([name]) => name === type)?.[1]
      expect(handler).toBeTypeOf('function')
      expect(removed).toHaveBeenCalledWith(type, handler)
    }
    fire('focus')
    fire('online')
    expect(healthMock).toHaveBeenCalledOnce()
  })
})
