import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach, beforeAll } from 'vitest'

/**
 * Frontend tests never talk to a real server: API calls are mocked at the
 * service boundary, and any request that slips through fails loudly here
 * instead of reaching the backend, Qdrant or Gemini.
 */
beforeAll(() => {
  const blocked = () => {
    throw new Error('Network access is blocked in frontend tests; mock the API call instead.')
  }
  XMLHttpRequest.prototype.open = blocked
  XMLHttpRequest.prototype.send = blocked
  globalThis.fetch = blocked
})

/**
 * jsdom has no layout, so window.scrollTo only logs "Not implemented". A no-op
 * keeps test output clean; tests that care spy on it. Real scrolling is checked
 * in a browser.
 */
beforeAll(() => {
  window.scrollTo = () => {}
})

afterEach(() => {
  cleanup()
})
