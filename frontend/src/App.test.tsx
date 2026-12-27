import { useEffect } from 'react'
import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, useLocation, useNavigate, type NavigateFunction } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import indexHtml from '../index.html?raw'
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

function renderApp(path = '/ask') {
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
  it("has one answer announcer; the only other status region is the top bar's server announcer", async () => {
    renderApp()
    const serverStatus = await screen.findByText('Server online')
    const announcer = screen.getByTestId('answer-announcer')
    const serverAnnouncer = screen.getByTestId('server-announcer')

    expect(screen.getAllByRole('status')).toEqual([serverAnnouncer, announcer])
    expect(within(screen.getAllByRole('banner')[0]).getByRole('status')).toBe(serverAnnouncer)
    expect(screen.getByRole('main')).toContainElement(announcer)
    // "Server online" is visible but not live: it is not read out on every page load.
    expect(serverAnnouncer).toHaveTextContent(/^$/)
    expect(serverStatus.closest('[role=status], [role=alert], [aria-live]')).toBeNull()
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

    expect(navLabels()).toEqual(['Home', 'Ask SafeLanka AI', 'Knowledge Library', 'Preparedness Guide', 'About the Project'])
    expect(await screen.findByRole('heading', { level: 1, name: 'Page not found' })).toBeInTheDocument()
    expect(screen.queryByText('Add documents')).not.toBeInTheDocument()
    expect(uploadDocument).not.toHaveBeenCalled()
  })

  it('shows Documents in the navigation and at /documents when the flag is "true"', async () => {
    vi.stubEnv('VITE_ENABLE_DOCUMENT_UPLOAD', 'true')
    renderApp('/documents')

    expect(navLabels()).toEqual([
      'Home',
      'Ask SafeLanka AI',
      'Knowledge Library',
      'Documents',
      'Preparedness Guide',
      'About the Project',
    ])
    expect(await screen.findByRole('heading', { level: 1, name: 'Add documents' })).toBeInTheDocument()
    const [desktopNav] = screen.getAllByRole('navigation', { name: 'Main' })
    expect(within(desktopNav).getByRole('link', { name: 'Documents' })).toHaveAttribute('aria-current', 'page')
  })

  it('always has the Search page', async () => {
    vi.stubEnv('VITE_ENABLE_DOCUMENT_UPLOAD', 'false')
    renderApp('/search')

    expect(await screen.findByRole('heading', { level: 1, name: 'Search the documents' })).toBeInTheDocument()
    const [desktopNav] = screen.getAllByRole('navigation', { name: 'Main' })
    expect(within(desktopNav).getByRole('link', { name: 'Knowledge Library' })).toHaveAttribute('aria-current', 'page')
    expect(within(desktopNav).getByRole('link', { name: 'Ask SafeLanka AI' })).not.toHaveAttribute('aria-current')
  })

  it('moves between pages from the navigation', async () => {
    vi.stubEnv('VITE_ENABLE_DOCUMENT_UPLOAD', 'false')
    const user = userEvent.setup()
    renderApp('/ask')
    await screen.findByText('Server online')

    const [desktopNav] = screen.getAllByRole('navigation', { name: 'Main' })
    await user.click(within(desktopNav).getByRole('link', { name: 'Knowledge Library' }))
    expect(screen.getByRole('heading', { level: 1, name: 'Search the documents' })).toBeInTheDocument()
    await user.click(within(desktopNav).getByRole('link', { name: 'Ask SafeLanka AI' }))
    expect(screen.getByRole('heading', { level: 1, name: 'Ask a preparedness question' })).toBeInTheDocument()
  })

  it('keeps unknown paths as Page not found', async () => {
    renderApp('/no-such-page')
    expect(await screen.findByRole('heading', { level: 1, name: 'Page not found' })).toBeInTheDocument()
  })
})

let navigate: NavigateFunction
let currentPath = ''
/** Test-only: the router's navigate (for Back and Forward) and the current path. */
function RouterProbe() {
  const routerNavigate = useNavigate()
  const { pathname } = useLocation()
  // In an effect, not during render: tests read these after act() has flushed effects.
  useEffect(() => {
    navigate = routerNavigate
    currentPath = pathname
  })
  return null
}

function renderAppWithProbe(path = '/ask') {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
      <RouterProbe />
    </MemoryRouter>,
  )
}

const desktopLink = (name: string) =>
  within(screen.getAllByRole('navigation', { name: 'Main' })[0]).getByRole('link', { name })
const heading = (name: string) => screen.getByRole('heading', { level: 1, name })

describe('moving between pages: scroll, focus and announcement', () => {
  beforeEach(() => {
    vi.stubEnv('VITE_ENABLE_DOCUMENT_UPLOAD', 'false')
  })

  it('leaves focus and scroll alone on the first load', async () => {
    const scrollTo = vi.spyOn(window, 'scrollTo')
    renderAppWithProbe('/search')
    await screen.findByText('Server online')

    expect(document.activeElement).toBe(document.body)
    expect(scrollTo).not.toHaveBeenCalled()
  })

  it('scrolls to the top and focuses the new page heading after a nav link', async () => {
    const scrollTo = vi.spyOn(window, 'scrollTo')
    const user = userEvent.setup()
    renderAppWithProbe('/ask')
    await screen.findByText('Server online')

    await user.click(desktopLink('Knowledge Library'))

    expect(currentPath).toBe('/search')
    expect(scrollTo).toHaveBeenCalledOnce()
    expect(scrollTo).toHaveBeenCalledWith(0, 0)
    expect(heading('Search the documents')).toHaveFocus()
    // A focus target only: not added to the tab order.
    expect(heading('Search the documents')).toHaveAttribute('tabindex', '-1')
  })

  it('announces the new page once: by focusing its only h1, with no live-region message', async () => {
    const user = userEvent.setup()
    renderAppWithProbe('/ask')
    await screen.findByText('Server online')

    await user.click(desktopLink('Knowledge Library'))

    const headings = screen.getAllByRole('heading', { level: 1 })
    expect(headings).toHaveLength(1)
    expect(document.activeElement).toBe(headings[0])
    expect(document.title).toBe('Search documents · SafeLanka AI')
    // Live regions say nothing about the page change.
    expect(screen.getByTestId('search-announcer')).toHaveTextContent(/^$/)
    const liveText = screen.getAllByRole('status').map((region) => region.textContent)
    expect(liveText).toEqual(['', ''])
    expect(document.querySelectorAll('[aria-live]:not([role=status])').length).toBe(1) // the character counter only
  })

  it('does not move focus or scroll when the current page is chosen again', async () => {
    const user = userEvent.setup()
    renderAppWithProbe('/search')
    await screen.findByText('Server online')
    const scrollTo = vi.spyOn(window, 'scrollTo')

    await user.click(desktopLink('Knowledge Library'))

    expect(scrollTo).not.toHaveBeenCalled()
    expect(desktopLink('Knowledge Library')).toHaveFocus()
  })

  it("turns off the browser's own scroll restoration, so Back and Forward start at the top", async () => {
    // jsdom has no history.scrollRestoration; define it as a browser would.
    Object.defineProperty(window.history, 'scrollRestoration', { value: 'auto', writable: true, configurable: true })
    try {
      renderAppWithProbe('/ask')
      await screen.findByText('Server online')
      expect(window.history.scrollRestoration).toBe('manual')
    } finally {
      delete (window.history as { scrollRestoration?: string }).scrollRestoration
    }
  })

  it('handles Back and Forward like any other page change', async () => {
    const user = userEvent.setup()
    renderAppWithProbe('/ask')
    await screen.findByText('Server online')
    await user.click(desktopLink('Knowledge Library'))
    const scrollTo = vi.spyOn(window, 'scrollTo')

    act(() => void navigate(-1))
    expect(currentPath).toBe('/ask')
    expect(heading('Ask a preparedness question')).toHaveFocus()
    expect(desktopLink('Ask SafeLanka AI')).toHaveAttribute('aria-current', 'page')
    expect(document.title).toBe('Ask a question · SafeLanka AI')

    act(() => void navigate(1))
    expect(currentPath).toBe('/search')
    expect(heading('Search the documents')).toHaveFocus()
    expect(desktopLink('Knowledge Library')).toHaveAttribute('aria-current', 'page')
    expect(scrollTo).toHaveBeenCalledTimes(2)
  })

  it('focuses the heading of the 404 page and of the Documents page', async () => {
    vi.stubEnv('VITE_ENABLE_DOCUMENT_UPLOAD', 'true')
    renderAppWithProbe('/ask')
    await screen.findByText('Server online')

    act(() => void navigate('/no-such-page'))
    expect(heading('Page not found')).toHaveFocus()

    act(() => void navigate('/documents'))
    expect(heading('Add documents')).toHaveFocus()
  })

  it('choosing a page in the mobile menu closes it and focuses the new heading', async () => {
    const user = userEvent.setup()
    renderAppWithProbe('/ask')
    await screen.findByText('Server online')

    await user.click(screen.getByRole('button', { name: 'Open menu' }))
    await user.click(within(document.getElementById('mobile-navigation')!).getByRole('link', { name: 'Knowledge Library' }))

    expect(document.getElementById('mobile-navigation')).toBeNull()
    expect(heading('Search the documents')).toHaveFocus()
  })

  it('keeps citation navigation within the page: focus goes to the source card, not the heading', async () => {
    vi.mocked(askQuestion).mockResolvedValue({
      answer: 'Move to higher ground [2]. Switch off the power [1].',
      status: 'answered',
      sources: [
        { source_id: 1, filename: 'test-power-guide.pdf', page_number: 3, document_id: 'test-doc-1', cited: true },
        { source_id: 2, filename: 'test-flood-guide.pdf', page_number: 7, document_id: 'test-doc-2', cited: true },
      ],
      source_ids: [1, 2],
      model: 'test-model',
      citation_status: 'valid',
      cited_source_ids: [2, 1],
      invalid_citations: [],
    })
    const user = userEvent.setup()
    renderAppWithProbe('/ask')
    await screen.findByText('Server online')
    const scrollTo = vi.spyOn(window, 'scrollTo')

    await user.click(screen.getByRole('textbox', { name: 'Your question' }))
    await user.paste('What should I do in a flood?')
    await user.click(screen.getByRole('button', { name: 'Ask' }))
    // Working within the page does not move focus to the heading.
    expect(screen.getByRole('button', { name: /^Ask/ })).toHaveFocus()

    const sources = await screen.findByRole('region', { name: 'Sources (2)' })
    const [first] = screen.getAllByRole('link', { name: /^Source 2:/ })
    await user.click(first)

    const card = within(sources).getAllByRole('listitem').find((item) => item.getAttribute('aria-label')?.startsWith('Source 2:'))!
    expect(card).toHaveFocus()
    expect(currentPath).toBe('/ask')
    expect(scrollTo).not.toHaveBeenCalled()
    expect(heading('Ask a preparedness question')).not.toHaveFocus()
  })
})

describe('source wording (C1)', () => {
  // The app cannot verify where a document came from, so it must not call its documents official.
  const OVERCLAIM = /official (pdf )?documents|grounded in official|uploaded official/i

  it.each([
    ['/', 'Be prepared. Stay informed.'],
    ['/ask', 'Ask a preparedness question'],
    ['/search', 'Search the documents'],
    ['/documents', 'Add documents'],
    ['/guide', 'Find guidance by hazard'],
    ['/about', 'How SafeLanka AI works'],
  ])('%s makes no claim that the knowledge base holds only official documents, and keeps its safety notices', async (path, title) => {
    vi.stubEnv('VITE_ENABLE_DOCUMENT_UPLOAD', 'true')
    renderApp(path)
    await screen.findByRole('heading', { level: 1, name: title })
    await screen.findByText('Server online')

    expect(document.body).not.toHaveTextContent(OVERCLAIM)
    // The footer keeps the disclaimer and describes the knowledge base accurately.
    const footer = screen.getByRole('contentinfo')
    expect(footer).toHaveTextContent('it does not replace official emergency alerts')
    expect(footer).toHaveTextContent('Answers are AI-generated using available knowledge-base information.')
    expect(footer).toHaveTextContent('The knowledge base is intended to contain trusted disaster-preparedness resources.')
  })

  it('keeps the meta description free of the official-documents claim', () => {
    expect(indexHtml).toMatch(/<meta name="description"/)
    expect(indexHtml).not.toMatch(OVERCLAIM)
    expect(indexHtml).toMatch(/using information retrieved from its knowledge base/)
  })
})
