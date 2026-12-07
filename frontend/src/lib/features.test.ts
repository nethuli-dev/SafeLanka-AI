import { afterEach, describe, expect, it, vi } from 'vitest'

import { isDocumentUploadEnabled, parseFlag } from './features'

afterEach(() => {
  vi.unstubAllEnvs()
})

describe('parseFlag', () => {
  it.each(['true', 'TRUE', ' True ', true])('is on for %j', (value) => {
    expect(parseFlag(value)).toBe(true)
  })

  it.each([undefined, '', 'false', 'FALSE', '0', '1', 'yes', 'on', 'enabled', 'true!', false])('is off for %j', (value) => {
    expect(parseFlag(value)).toBe(false)
  })
})

describe('isDocumentUploadEnabled', () => {
  it('is off when VITE_ENABLE_DOCUMENT_UPLOAD is missing (the default)', () => {
    vi.stubEnv('VITE_ENABLE_DOCUMENT_UPLOAD', undefined)
    expect(isDocumentUploadEnabled()).toBe(false)
  })

  it('is off when it is "false"', () => {
    vi.stubEnv('VITE_ENABLE_DOCUMENT_UPLOAD', 'false')
    expect(isDocumentUploadEnabled()).toBe(false)
  })

  it('is on only when it is "true"', () => {
    vi.stubEnv('VITE_ENABLE_DOCUMENT_UPLOAD', 'true')
    expect(isDocumentUploadEnabled()).toBe(true)
  })
})
