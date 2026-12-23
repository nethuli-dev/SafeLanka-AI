import { describe, expect, it } from 'vitest'

import { ApiUrlConfigurationError, validateProductionApiBaseUrl } from './apiUrlValidation'

describe('validateProductionApiBaseUrl', () => {
  it.each([
    ['https://api.example.com', 'https://api.example.com'],
    ['  https://api.example.com/  ', 'https://api.example.com'],
    ['https://api.example.com//', 'https://api.example.com'],
    ['https://safelanka-api.onrender.com', 'https://safelanka-api.onrender.com'],
    ['https://api.example.com:8443', 'https://api.example.com:8443'],
    ['https://example.com/backend', 'https://example.com/backend'],
  ])('accepts %j as %j', (value, expected) => {
    expect(validateProductionApiBaseUrl(value)).toBe(expected)
  })

  it.each([undefined, '', '   ', '///'])('refuses a missing value (%j)', (value) => {
    expect(() => validateProductionApiBaseUrl(value)).toThrow(/VITE_API_BASE_URL is not set\./)
  })

  it.each([
    ['http://api.example.com', /must use https:\/\//],
    ['ftp://api.example.com', /must use https:\/\//],
    ['api.example.com', /is not a valid URL/],
    ['not a url', /must not contain spaces/],
    ['https://user:secret@api.example.com', /must not contain a user name or password/],
    ['https://api.example.com?debug=1', /must not contain a query string or fragment/],
    ['https://api.example.com#x', /must not contain a query string or fragment/],
    ['https://localhost:8000', /not this computer/],
    ['https://127.0.0.1:8000', /not this computer/],
    ['https://127.1.2.3', /not this computer/],
    ['https://[::1]:8000', /not this computer/],
    ['https://0.0.0.0', /not this computer/],
    ['https://app.localhost', /not this computer/],
    ['http://127.0.0.1:8000', /must use https:\/\//], // the development fallback
  ])('refuses %j', (value, message) => {
    expect(() => validateProductionApiBaseUrl(value)).toThrow(message)
  })

  it('explains how to fix the build and names the local alternative', () => {
    expect(() => validateProductionApiBaseUrl(undefined)).toThrow(ApiUrlConfigurationError)
    expect(() => validateProductionApiBaseUrl(undefined)).toThrow(/https:\/\/api\.example\.com/)
    expect(() => validateProductionApiBaseUrl(undefined)).toThrow(/--mode local-preview/)
  })

  it('never repeats the configured value in the error', () => {
    const value = 'https://admin:hunter2@api.example.com'
    let message = ''
    try {
      validateProductionApiBaseUrl(value)
    } catch (error) {
      message = (error as Error).message
    }
    expect(message).not.toBe('')
    expect(message).not.toContain('hunter2')
    expect(message).not.toContain(value)
  })
})
