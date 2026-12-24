import { render, screen, waitFor } from '@testing-library/react'
import type { AxiosRequestConfig } from 'axios'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { apiClient } from '../../api/client'
import { en } from '../../i18n/messages/en'
import { ApiStatus } from './ApiStatus'

// M6: a VITE_API_BASE_URL that names the wrong host (for example the Vercel site itself,
// which answers every path with index.html and HTTP 200) must not show "Server online".

const INDEX_HTML = '<!doctype html><html><head><title>SafeLanka AI</title></head><body><div id="root"></div></body></html>'

function answerHealth(data: unknown) {
  return vi.spyOn(apiClient, 'request').mockImplementation(async (config: AxiosRequestConfig) => {
    if (config.url !== '/health') throw new Error(`unexpected request to ${config.url}`)
    return { data }
  })
}

afterEach(() => vi.restoreAllMocks())

describe('server status through the real API client', () => {
  it('shows online for the backend health reply', async () => {
    answerHealth({ status: 'healthy', application: 'SafeLanka AI' })
    render(<ApiStatus />)
    await waitFor(() => expect(screen.getByTestId('server-status')).toHaveTextContent(en.serverStatus.online))
  })

  it.each([
    ['an HTML page (HTTP 200)', INDEX_HTML],
    ['an empty body (HTTP 200)', ''],
  ])('shows unavailable, and announces it, for %s', async (_name, data) => {
    answerHealth(data)
    render(<ApiStatus />)
    await waitFor(() => expect(screen.getByTestId('server-status')).toHaveTextContent(en.serverStatus.offline))
    expect(screen.getByTestId('server-status')).not.toHaveTextContent(en.serverStatus.online)
    expect(screen.getByTestId('server-announcer')).toHaveTextContent(en.serverStatus.unreachable)
  })
})
