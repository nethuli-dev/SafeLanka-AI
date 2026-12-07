import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import App from './App'
import { askQuestion } from './api/ask'
import { uploadDocument } from './api/documents'
import { getHealth } from './api/health'

// Every API call the app makes is mocked; no request leaves the test.
vi.mock('./api/ask', () => ({ askQuestion: vi.fn() }))
vi.mock('./api/health', () => ({ getHealth: vi.fn() }))
vi.mock('./api/search', () => ({ searchKnowledgeBase: vi.fn() }))
vi.mock('./api/documents', () => ({ uploadDocument: vi.fn() }))

beforeEach(() => {
  vi.mocked(askQuestion).mockReset()
  vi.mocked(getHealth).mockReset().mockResolvedValue({ status: 'healthy', application: 'SafeLanka AI' })
})

afterEach(() => {
  vi.unstubAllEnvs()
})

function renderApp(path = '/') {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  )
}

/** Labels of the desktop navigation (the mobile menu repeats the same links). */
function navLabels() {
  const [desktopNav] = screen.getAllByRole('navigation', { name: 'Main' })
  return within(desktopNav).getAllByRole('link').map((link) => link.textContent)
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

describe('routes and the document upload flag', () => {
  it.each([
    ['missing', undefined],
    ['empty', ''],
    ['"false"', 'false'],
    ['"yes"', 'yes'],
  ])('hides Documents when VITE_ENABLE_DOCUMENT_UPLOAD is %s', async (_name, value) => {
    vi.stubEnv('VITE_ENABLE_DOCUMENT_UPLOAD', value)
    renderApp('/documents')

    expect(navLabels()).toEqual(['Ask', 'Search'])
    expect(await screen.findByRole('heading', { level: 1, name: 'Page not found' })).toBeInTheDocument()
    expect(screen.queryByText('Add documents')).not.toBeInTheDocument()
    expect(uploadDocument).not.toHaveBeenCalled()
  })

  it('shows Documents in the navigation and at /documents when the flag is "true"', async () => {
    vi.stubEnv('VITE_ENABLE_DOCUMENT_UPLOAD', 'true')
    renderApp('/documents')

    expect(navLabels()).toEqual(['Ask', 'Search', 'Documents'])
    expect(await screen.findByRole('heading', { level: 1, name: 'Add documents' })).toBeInTheDocument()
    const [desktopNav] = screen.getAllByRole('navigation', { name: 'Main' })
    expect(within(desktopNav).getByRole('link', { name: 'Documents' })).toHaveAttribute('aria-current', 'page')
  })

  it('always has the Search page', async () => {
    vi.stubEnv('VITE_ENABLE_DOCUMENT_UPLOAD', 'false')
    renderApp('/search')

    expect(await screen.findByRole('heading', { level: 1, name: 'Search the documents' })).toBeInTheDocument()
    const [desktopNav] = screen.getAllByRole('navigation', { name: 'Main' })
    expect(within(desktopNav).getByRole('link', { name: 'Search' })).toHaveAttribute('aria-current', 'page')
    expect(within(desktopNav).getByRole('link', { name: 'Ask' })).not.toHaveAttribute('aria-current')
  })

  it('moves between pages from the navigation', async () => {
    vi.stubEnv('VITE_ENABLE_DOCUMENT_UPLOAD', 'false')
    const user = userEvent.setup()
    renderApp('/')
    await screen.findByText('Server online')

    const [desktopNav] = screen.getAllByRole('navigation', { name: 'Main' })
    await user.click(within(desktopNav).getByRole('link', { name: 'Search' }))
    expect(screen.getByRole('heading', { level: 1, name: 'Search the documents' })).toBeInTheDocument()
    await user.click(within(desktopNav).getByRole('link', { name: 'Ask' }))
    expect(screen.getByRole('heading', { level: 1, name: 'Ask a preparedness question' })).toBeInTheDocument()
  })

  it('keeps unknown paths as Page not found', async () => {
    renderApp('/no-such-page')
    expect(await screen.findByRole('heading', { level: 1, name: 'Page not found' })).toBeInTheDocument()
  })
})
