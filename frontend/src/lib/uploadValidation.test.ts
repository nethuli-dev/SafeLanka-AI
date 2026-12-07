import { describe, expect, it } from 'vitest'

import { UPLOAD_MAX_BYTES } from '../api/types'
import { formatFileSize, uploadProblem } from './uploadValidation'

const file = (name: string, size = 1000) => ({ name, size })

describe('uploadProblem', () => {
  it.each(['guide.pdf', 'GUIDE.PDF', 'Flood Guide.Pdf', 'ගංවතුර.pdf', 'a.pdf'])('accepts %j', (name) => {
    expect(uploadProblem(file(name))).toBeNull()
  })

  it.each(['guide.docx', 'guide.pdf.exe', 'guide', '.pdf', 'pdf', '', 'folder/.pdf', 'guide.pdf '])('rejects the name %j', (name) => {
    expect(uploadProblem(file(name))).toBe('Only PDF files can be uploaded. Choose a file ending in .pdf.')
  })

  it('looks only at the last part of a path, like the backend', () => {
    expect(uploadProblem(file('C:\\Users\\me\\guide.pdf'))).toBeNull()
    expect(uploadProblem(file('docs/guide.pdf'))).toBeNull()
  })

  it('rejects an empty file', () => {
    expect(uploadProblem(file('guide.pdf', 0))).toBe('This file is empty. Choose a PDF that contains text.')
  })

  it('accepts exactly 15 MB and rejects one byte more', () => {
    expect(UPLOAD_MAX_BYTES).toBe(15 * 1024 * 1024)
    expect(uploadProblem(file('guide.pdf', UPLOAD_MAX_BYTES))).toBeNull()
    expect(uploadProblem(file('guide.pdf', UPLOAD_MAX_BYTES + 1))).toBe(
      'This file is just over the 15 MB limit. Choose a smaller PDF.',
    )
    expect(uploadProblem(file('guide.pdf', 20 * 1024 * 1024))).toBe(
      'This file is 20 MB, which is over the 15 MB limit. Choose a smaller PDF.',
    )
  })
})

describe('formatFileSize', () => {
  it.each([
    [0, '0 bytes'],
    [1, '1 byte'],
    [1023, '1023 bytes'],
    [1024, '1 KB'],
    [1536, '1.5 KB'],
    [1024 * 1024, '1 MB'],
    [2.25 * 1024 * 1024, '2.3 MB'],
    [15 * 1024 * 1024, '15 MB'],
  ])('%i bytes is %s', (bytes, expected) => {
    expect(formatFileSize(bytes)).toBe(expected)
  })
})
