import { afterEach, describe, expect, it, vi } from 'vitest'

import { putFileInInput } from './fileInput'

const pdf = (name = 'dropped-guide.pdf') => new File(['%PDF-1.4'], name, { type: 'application/pdf' })

/** A minimal DataTransfer, as browsers provide it (jsdom has none). */
class FakeDataTransfer {
  private readonly list: File[] = []
  readonly items = { add: (file: File) => void this.list.push(file) }
  get files() {
    return Object.assign([...this.list], { item: (i: number) => this.list[i] ?? null }) as unknown as FileList
  }
}

/** Make this input behave like a browser input whose `files` can be assigned. */
function assignableFiles(input: HTMLInputElement, { ignoreAssignments = false } = {}) {
  let current: FileList | null = null
  Object.defineProperty(input, 'files', {
    configurable: true,
    get: () => current,
    set: (value: FileList) => {
      if (!ignoreAssignments) current = value
    },
  })
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('putFileInInput', () => {
  it('falls back to an empty input where DataTransfer is unavailable (real jsdom input)', () => {
    expect(typeof globalThis.DataTransfer).toBe('undefined')
    const input = document.createElement('input')
    input.type = 'file'

    expect(putFileInInput(input, pdf())).toBe(false)
    expect(input.value).toBe('')
    expect(input.files?.length ?? 0).toBe(0)
  })

  it('puts the file in the input where the browser supports it', () => {
    vi.stubGlobal('DataTransfer', FakeDataTransfer)
    const input = document.createElement('input')
    input.type = 'file'
    assignableFiles(input)
    const file = pdf()

    expect(putFileInInput(input, file)).toBe(true)
    expect(input.files).toHaveLength(1)
    expect(input.files?.[0]).toBe(file)
  })

  it('does not trust an assignment the browser silently ignored', () => {
    vi.stubGlobal('DataTransfer', FakeDataTransfer)
    const input = document.createElement('input')
    input.type = 'file'
    assignableFiles(input, { ignoreAssignments: true })

    expect(putFileInInput(input, pdf())).toBe(false)
  })

  it('does nothing without an input', () => {
    expect(putFileInInput(null, pdf())).toBe(false)
  })
})
