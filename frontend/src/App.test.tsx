import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import App from './App'
import { askQuestion } from './api/ask'
import { getHealth } from './api/health'

// Both API calls the app makes are mocked; no request leaves the test.
vi.mock('./api/ask', () => ({ askQuestion: vi.fn() }))
vi.mock('./api/health', () => ({ getHealth: vi.fn() }))

beforeEach(() => {
  vi.mocked(askQuestion).mockReset()
  vi.mocked(getHealth).mockReset().mockResolvedValue({ status: 'healthy', application: 'SafeLanka AI' })
})

function renderApp() {
  return render(
    <MemoryRouter initialEntries={['/']}>
      <App />
    </MemoryRouter>,
  )
}

describe('App shell with the Ask page', () => {
  it('has one answer announcer; the only other status region is the footer server status', async () => {
    renderApp()
    const serverStatus = await screen.findByText('Server online')
    const announcer = screen.getByTestId('answer-announcer')

    expect(screen.getAllByRole('status')).toEqual([announcer, serverStatus])
    expect(within(screen.getByRole('contentinfo')).getByRole('status')).toBe(serverStatus)
    expect(screen.getByRole('main')).toContainElement(announcer)
  })

  it('announces the answer in the page announcer, not in the server status', async () => {
    vi.mocked(askQuestion).mockResolvedValue({
      answer: 'Test answer from the test fixture [1].',
      status: 'answered',
      sources: [],
      source_ids: [1],
      model: 'test-model',
      citation_status: 'valid',
      cited_source_ids: [1],
      invalid_citations: [],
    })
    const user = userEvent.setup()
    renderApp()
    await screen.findByText('Server online')

    await user.click(screen.getByRole('textbox', { name: 'Your question' }))
    await user.paste('Flood?')
    await user.click(screen.getByRole('button', { name: 'Ask' }))

    await screen.findByText('Test answer from the test fixture [1].')
    expect(screen.getByTestId('answer-announcer')).toHaveTextContent('Answer ready. It is shown in the Answer section.')
    // A healthy server status says nothing about the knowledge base or Gemini.
    expect(screen.getByText('Server online')).toBeInTheDocument()
    expect(askQuestion).toHaveBeenCalledOnce()
  })
})
