import { describe, expect, it } from 'vitest'

import { safeExternalUrl } from './urls'

describe('safeExternalUrl', () => {
  it('accepts absolute https URLs', () => {
    expect(safeExternalUrl('https://www.dmc.gov.lk/guide.pdf')).toBe('https://www.dmc.gov.lk/guide.pdf')
    expect(safeExternalUrl('  https://example.org/a?b=1#c  ')).toBe('https://example.org/a?b=1#c')
  })

  it.each([
    'javascript:alert(1)',
    'JavaScript:alert(1)',
    ' javascript:alert(1)',
    'java\tscript:alert(1)',
    'data:text/html,<script>alert(1)</script>',
    'vbscript:msgbox(1)',
    'file:///etc/passwd',
    'http://example.org/insecure',
    'ftp://example.org/file',
    '//example.org/protocol-relative',
    '/relative/path',
    'guide.pdf',
    'https://user:pass@example.org/',
    'https://',
    '',
  ])('rejects %j', (value) => {
    expect(safeExternalUrl(value)).toBeNull()
  })

  it('rejects non-string values', () => {
    for (const value of [undefined, null, 42, {}, ['https://example.org']]) {
      expect(safeExternalUrl(value)).toBeNull()
    }
  })
})
