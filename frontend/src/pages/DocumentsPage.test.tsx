import { act, fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { uploadDocument, type UploadOptions } from '../api/documents'
import { toApiError } from '../api/errors'
import { UPLOAD_MAX_BYTES, type DocumentUploadResponse } from '../api/types'
import { PROCESSING_INTERRUPTED_NOTE, UPLOAD_TIMEOUT_MESSAGE } from '../components/documents/UploadStatusPanel'
import { cancelFailure, httpFailure, networkFailure, timeoutFailure } from '../test/axiosErrors'
import { ALREADY_ADDED_MESSAGE, DocumentsPage, NO_FILE_MESSAGE, ONE_FILE_MESSAGE } from './DocumentsPage'

// The API boundary: nothing is uploaded anywhere.
vi.mock('../api/documents', () => ({ uploadDocument: vi.fn() }))
const uploadMock = vi.mocked(uploadDocument)

const RESPONSE: DocumentUploadResponse = {
  message: 'PDF processed and stored successfully.',
  document_id: '0b7f6a52-1111-4222-8333-444455556666',
  filename: 'test-flood-guide.pdf',
  file_hash: 'f'.repeat(64),
  total_pages: 12,
  total_chunks: 48,
  stored_vectors: 48,
}

function pdf(name = 'test-flood-guide.pdf', size?: number) {
  const file = new File(['%PDF-1.4 test content'], name, { type: 'application/pdf' })
  if (size !== undefined) Object.defineProperty(file, 'size', { value: size })
  return file
}

/** A pending upload whose progress, result and abort the test controls. */
function controlledUpload() {
  const control = {
    options: {} as UploadOptions,
    resolve: (_value: DocumentUploadResponse) => {},
    reject: (_reason: unknown) => {},
  }
  uploadMock.mockImplementation((_file, options) => {
    control.options = options ?? {}
    return new Promise((resolve, reject) => {
      control.resolve = resolve
      control.reject = reject
      options?.signal?.addEventListener('abort', () => reject(toApiError(cancelFailure(), 'knowledge-base')))
    })
  })
  return {
    progress: (fraction: number | null) => act(() => control.options.onProgress?.(fraction)),
    succeed: (value = RESPONSE) => act(async () => control.resolve(value)),
    fail: (reason: unknown) => act(async () => control.reject(reason)),
    signal: () => control.options.signal!,
  }
}

function setup({ applyAccept = true } = {}) {
  const user = userEvent.setup({ applyAccept })
  const view = render(
    <MemoryRouter>
      <DocumentsPage />
    </MemoryRouter>,
  )
  const input = screen.getByLabelText('Choose a PDF') as HTMLInputElement
  const uploadButton = () => screen.getByRole('button', { name: /^Upload/ })
  const announcer = () => screen.getByTestId('upload-announcer')
  const status = () => screen.getByRole('region', { name: 'Upload status' })
  return { user, view, input, uploadButton, announcer, status }
}

beforeEach(() => {
  uploadMock.mockReset()
})

/** The document may have been stored, so the title must not say that it was not. */
function expectUnconfirmedTitle(alert: HTMLElement) {
  expect(alert).toHaveTextContent('Could not confirm that the document was added')
  expect(alert).not.toHaveTextContent('The document could not be added')
}

describe('DocumentsPage', () => {
  it('states the limits and that uploads are for local development only', () => {
    setup()
    expect(screen.getByText('PDF files only, up to 15 MB and 300 pages.')).toBeInTheDocument()
    expect(screen.getByText('The PDF must contain selectable text. Scanned PDFs are not supported yet.')).toBeInTheDocument()
    expect(screen.getByText('Password-protected PDFs are not supported.')).toBeInTheDocument()
    expect(screen.getByText('For local development only')).toBeInTheDocument()
    expect(screen.getByText(/not protected by sign-in/)).toBeInTheDocument()
    // Only uploading exists: no listing, deleting or downloading.
    expect(screen.queryByRole('button', { name: /delete|remove|download/i })).not.toBeInTheDocument()
    expect(screen.queryByText(/your documents|uploaded documents list/i)).not.toBeInTheDocument()
  })

  it('has an accessible PDF file picker', () => {
    const { input } = setup()
    expect(input).toHaveAttribute('type', 'file')
    expect(input).toHaveAttribute('accept', '.pdf,application/pdf')
    expect(input).toHaveAccessibleDescription(expect.stringContaining('PDF files only, up to 15 MB and 300 pages.'))
  })

  describe('choosing a file', () => {
    it('shows the chosen file and uploads it with a signal and progress handler', async () => {
      controlledUpload()
      const { user, input, uploadButton } = setup()
      const file = pdf()

      await user.upload(input, file)
      expect(screen.getByTestId('selected-file')).toHaveTextContent('Selected: test-flood-guide.pdf (21 bytes)')
      await user.click(uploadButton())

      expect(uploadMock).toHaveBeenCalledOnce()
      const [sent, options] = uploadMock.mock.calls[0]
      expect(sent).toBe(file)
      expect(options?.signal).toBeInstanceOf(AbortSignal)
      expect(options?.onProgress).toBeTypeOf('function')
    })

    it('asks for a file when none is chosen', async () => {
      const { user, uploadButton } = setup()
      await user.click(uploadButton())
      expect(screen.getByRole('alert')).toHaveTextContent(NO_FILE_MESSAGE)
      expect(uploadMock).not.toHaveBeenCalled()
    })

    it.each([
      ['a non-PDF name', pdf('notes.txt'), 'Only PDF files can be uploaded. Choose a file ending in .pdf.'],
      ['an empty file', pdf('empty.pdf', 0), 'This file is empty. Choose a PDF that contains text.'],
      ['a file just over 15 MB', pdf('big.pdf', UPLOAD_MAX_BYTES + 1), 'This file is just over the 15 MB limit. Choose a smaller PDF.'],
      ['a 40 MB file', pdf('huge.pdf', 40 * 1024 * 1024), 'This file is 40 MB, which is over the 15 MB limit. Choose a smaller PDF.'],
    ])('rejects %s before uploading', async (_name, file, message) => {
      // applyAccept off: browsers let users pick "All files" despite the accept hint.
      const { user, input, uploadButton } = setup({ applyAccept: false })

      await user.upload(input, file)
      expect(screen.getByRole('alert')).toHaveTextContent(message)
      expect(input).toHaveAttribute('aria-invalid', 'true')

      await user.click(uploadButton())
      expect(uploadMock).not.toHaveBeenCalled()
    })

    it('accepts a file of exactly 15 MB', async () => {
      controlledUpload()
      const { user, input, uploadButton } = setup()
      await user.upload(input, pdf('limit.pdf', UPLOAD_MAX_BYTES))
      expect(screen.queryByRole('alert')).not.toBeInTheDocument()
      await user.click(uploadButton())
      expect(uploadMock).toHaveBeenCalledOnce()
    })

    it('accepts a PDF dropped on the drop area', async () => {
      controlledUpload()
      const { user, uploadButton } = setup()
      const file = pdf('dropped.pdf')

      fireEvent.drop(screen.getByTestId('upload-dropzone'), { dataTransfer: { files: [file] } })
      expect(screen.getByTestId('selected-file')).toHaveTextContent('dropped.pdf')
      await user.click(uploadButton())
      expect(uploadMock.mock.calls[0][0]).toBe(file)
    })

    it('does not start an upload when a file is dropped', () => {
      controlledUpload()
      setup()
      fireEvent.drop(screen.getByTestId('upload-dropzone'), { dataTransfer: { files: [pdf('dropped.pdf')] } })
      expect(uploadMock).not.toHaveBeenCalled()
      expect(screen.getByRole('button', { name: /^Upload/ })).toHaveAttribute('aria-disabled', 'false')
    })

    it('fallback: without DataTransfer the input stays empty, but its description names the dropped file', () => {
      // jsdom has no DataTransfer: this is the real fallback path, on the real input element.
      const { input } = setup()

      fireEvent.drop(screen.getByTestId('upload-dropzone'), { dataTransfer: { files: [pdf('dropped-guide.pdf')] } })

      expect(input.files?.length ?? 0).toBe(0)
      expect(input.value).toBe('')
      expect(screen.getByTestId('selected-file')).toHaveTextContent('Selected: dropped-guide.pdf')
      expect(input).toHaveAccessibleDescription(expect.stringContaining('Selected: dropped-guide.pdf'))
      expect(input).toHaveAttribute('aria-invalid', 'false')
    })

    it('puts the dropped file in the native input where the browser supports it', () => {
      class FakeDataTransfer {
        private readonly list: File[] = []
        readonly items = { add: (file: File) => void this.list.push(file) }
        get files() {
          return Object.assign([...this.list], { item: (i: number) => this.list[i] ?? null }) as unknown as FileList
        }
      }
      vi.stubGlobal('DataTransfer', FakeDataTransfer)
      try {
        const { input } = setup()
        let current: FileList | null = null
        Object.defineProperty(input, 'files', {
          configurable: true,
          get: () => current,
          set: (value: FileList) => {
            current = value
          },
        })
        const file = pdf('dropped-guide.pdf')

        fireEvent.drop(screen.getByTestId('upload-dropzone'), { dataTransfer: { files: [file] } })

        expect(input.files?.[0]).toBe(file)
        expect(screen.getByTestId('selected-file')).toHaveTextContent('Selected: dropped-guide.pdf')
      } finally {
        vi.unstubAllGlobals()
      }
    })

    it('rejects a dropped file that is too large, and names it for screen readers', async () => {
      const { user, input, uploadButton } = setup()

      fireEvent.drop(screen.getByTestId('upload-dropzone'), { dataTransfer: { files: [pdf('huge.pdf', 40 * 1024 * 1024)] } })

      expect(screen.getByRole('alert')).toHaveTextContent('This file is 40 MB, which is over the 15 MB limit. Choose a smaller PDF.')
      expect(input).toHaveAttribute('aria-invalid', 'true')
      expect(input).toHaveAccessibleDescription(expect.stringContaining('Selected: huge.pdf (40 MB)'))
      expect(input).toHaveAccessibleDescription(expect.stringContaining('over the 15 MB limit'))
      await user.click(uploadButton())
      expect(uploadMock).not.toHaveBeenCalled()
    })

    it('rejects a dropped non-PDF before uploading', async () => {
      const { user, input, uploadButton } = setup()

      fireEvent.drop(screen.getByTestId('upload-dropzone'), { dataTransfer: { files: [pdf('notes.docx')] } })

      expect(screen.getByRole('alert')).toHaveTextContent('Only PDF files can be uploaded. Choose a file ending in .pdf.')
      expect(input).toHaveAttribute('aria-invalid', 'true')
      await user.click(uploadButton())
      expect(uploadMock).not.toHaveBeenCalled()
    })

    it('rejects several dropped files and a dropped non-PDF', () => {
      setup()
      const zone = screen.getByTestId('upload-dropzone')

      fireEvent.drop(zone, { dataTransfer: { files: [pdf('a.pdf'), pdf('b.pdf')] } })
      expect(screen.getByRole('alert')).toHaveTextContent(ONE_FILE_MESSAGE)

      fireEvent.drop(zone, { dataTransfer: { files: [pdf('image.png')] } })
      expect(screen.getByRole('alert')).toHaveTextContent('Only PDF files can be uploaded.')
    })
  })

  describe('progress', () => {
    it('shows real upload progress, then an indeterminate processing state', async () => {
      const upload = controlledUpload()
      const { user, input, uploadButton, announcer, status } = setup()

      await user.upload(input, pdf())
      await user.click(uploadButton())

      let bar = within(status()).getByRole('progressbar', { name: 'Uploading test-flood-guide.pdf' })
      expect(bar).toHaveAttribute('value', '0')
      expect(announcer()).toHaveTextContent('Uploading test-flood-guide.pdf.')

      upload.progress(0.42)
      expect(bar).toHaveAttribute('value', '42')
      expect(within(status()).getByText('42% sent')).toBeInTheDocument()

      upload.progress(null)
      bar = within(status()).getByRole('progressbar', { name: 'Uploading test-flood-guide.pdf' })
      expect(bar).not.toHaveAttribute('value')
      expect(within(status()).getByText('Sending the file…')).toBeInTheDocument()

      upload.progress(1)
      const processing = within(status()).getByRole('progressbar', { name: 'Processing the document' })
      // No value: the server does not report processing progress, so none is claimed.
      expect(processing).not.toHaveAttribute('value')
      expect(within(status()).getByText(/The server does not report progress for this step/)).toBeInTheDocument()
      expect(status()).not.toHaveTextContent(/\d+%/)
      expect(announcer()).toHaveTextContent('Upload complete. The server is processing the document.')
    })

    it('keeps focus on Upload and blocks a second upload while busy', async () => {
      controlledUpload()
      const { user, input, uploadButton } = setup()

      await user.upload(input, pdf())
      await user.click(uploadButton())

      expect(uploadButton()).toHaveFocus()
      expect(uploadButton()).toHaveAttribute('aria-disabled', 'true')
      expect(uploadButton()).toHaveTextContent('Uploading…')
      expect(input).toBeDisabled()

      await user.dblClick(uploadButton())
      await user.keyboard('{Enter}')
      fireEvent.drop(screen.getByTestId('upload-dropzone'), { dataTransfer: { files: [pdf('other.pdf')] } })

      expect(uploadMock).toHaveBeenCalledOnce()
      expect(screen.getByTestId('selected-file')).toHaveTextContent('test-flood-guide.pdf')
    })
  })

  describe('success', () => {
    it('shows the statistics from the response, without the document ID or hash', async () => {
      const upload = controlledUpload()
      const { user, input, uploadButton, announcer, status } = setup()

      await user.upload(input, pdf())
      await user.click(uploadButton())
      upload.progress(1)
      await upload.succeed()

      const panel = status()
      expect(within(panel).getByText('Document added to the knowledge base')).toBeInTheDocument()
      const terms = within(panel).getAllByRole('term').map((term) => term.textContent)
      const values = within(panel).getAllByRole('definition').map((value) => value.textContent)
      expect(terms).toEqual(['File', 'Pages', 'Text sections created', 'Sections stored for search'])
      expect(values).toEqual(['test-flood-guide.pdf', '12', '48', '48'])
      expect(panel).not.toHaveTextContent(/0b7f6a52|ffffffff|hash|document id/i)
      expect(within(panel).getByRole('link', { name: 'search the documents' })).toHaveAttribute('href', '/search')
      expect(within(panel).getByRole('link', { name: 'ask a question' })).toHaveAttribute('href', '/ask')
      expect(announcer()).toHaveTextContent('Document added: 12 pages, 48 text sections.')
      expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    })

    it('does not upload the same file again', async () => {
      const upload = controlledUpload()
      const { user, input, uploadButton } = setup()

      await user.upload(input, pdf())
      await user.click(uploadButton())
      await upload.succeed()

      expect(uploadButton()).toHaveAttribute('aria-disabled', 'true')
      await user.click(uploadButton())
      expect(screen.getByRole('alert')).toHaveTextContent(ALREADY_ADDED_MESSAGE)
      expect(uploadMock).toHaveBeenCalledOnce()

      // Choosing another file clears the result and allows a new upload.
      await user.upload(input, pdf('second.pdf'))
      expect(screen.queryByText('Document added to the knowledge base')).not.toBeInTheDocument()
      expect(uploadButton()).toHaveAttribute('aria-disabled', 'false')
    })

    it('uses singular wording for one page and one section', async () => {
      const upload = controlledUpload()
      const { user, input, uploadButton, announcer } = setup()
      await user.upload(input, pdf())
      await user.click(uploadButton())
      await upload.succeed({ ...RESPONSE, total_pages: 1, total_chunks: 1, stored_vectors: 1 })
      expect(announcer()).toHaveTextContent('Document added: 1 page, 1 text section.')
    })
  })

  describe('errors', () => {
    it.each([
      ['400 not a PDF name', httpFailure(400, { detail: 'Only PDF files are supported.' }), 'Only PDF files are supported.'],
      ['400 invalid PDF', httpFailure(400, { detail: 'The uploaded file is not a valid PDF.' }), 'The uploaded file is not a valid PDF.'],
      ['409 duplicate', httpFailure(409, { detail: 'Duplicate document: this PDF has already been uploaded.' }), 'Duplicate document: this PDF has already been uploaded.'],
      ['413 too large', httpFailure(413, { detail: 'PDF file is too large. Maximum size is 15 MB.' }), 'PDF file is too large. Maximum size is 15 MB.'],
      ['422 encrypted', httpFailure(422, { detail: 'Password-protected PDFs are not supported.' }), 'Password-protected PDFs are not supported.'],
      ['422 too many pages', httpFailure(422, { detail: 'PDF exceeds the maximum of 300 pages.' }), 'PDF exceeds the maximum of 300 pages.'],
      ['422 unreadable', httpFailure(422, { detail: 'Unable to read this PDF document.' }), 'Unable to read this PDF document.'],
      [
        '422 scanned',
        httpFailure(422, { detail: 'No selectable text was found. This may be a scanned PDF. OCR support will be added later.' }),
        'No selectable text was found. This may be a scanned PDF. OCR support will be added later.',
      ],
      ['422 no chunks', httpFailure(422, { detail: 'No usable text chunks could be created.' }), 'No usable text chunks could be created.'],
      [
        '422 validation (file echoed in input)',
        httpFailure(422, { detail: [{ type: 'missing', loc: ['body', 'file'], msg: 'Field required', input: 'JVBERi0xLjQ=' }] }),
        'Please check your input and try again.',
      ],
      ['503 knowledge base', httpFailure(503, { detail: 'The knowledge base is temporarily unavailable.' }), 'The knowledge base is temporarily unavailable. Please try again later.'],
      ['502 bad gateway', httpFailure(502, '<html>502 Bad Gateway nginx</html>'), 'The knowledge base is temporarily unavailable. Please try again later.'],
      ['504 gateway timeout while uploading', httpFailure(504, '<html>504 Gateway Time-out</html>'), 'The knowledge base is temporarily unavailable. Please try again later.'],
      ['500 unexpected', httpFailure(500, { detail: 'An unexpected error occurred while processing or storing the PDF.' }), 'The server ran into a problem. Please try again.'],
      ['500 partial storage', httpFailure(500, { detail: 'Not all document chunks were stored successfully.' }), 'The server ran into a problem. Please try again.'],
      ['a network failure', networkFailure(), 'Cannot reach the SafeLanka AI server. Check your connection and try again.'],
    ])('shows %s safely, keeps the file, and retries only when asked', async (_name, failure, message) => {
      const upload = controlledUpload()
      const { user, input, uploadButton, announcer } = setup()

      await user.upload(input, pdf())
      await user.click(uploadButton())
      await upload.fail(toApiError(failure, 'knowledge-base'))

      const alert = screen.getByRole('alert')
      expect(alert).toHaveTextContent('The document could not be added')
      expect(alert).toHaveTextContent(message)
      expect(alert).toHaveTextContent('Your file is still selected, so you can try again.')
      expect(alert).not.toHaveTextContent(/JVBERi0|AI service|nginx|Gateway/)
      expect(announcer()).toHaveTextContent(/^$/)
      expect(screen.getByTestId('selected-file')).toHaveTextContent('test-flood-guide.pdf')
      expect(uploadButton()).toHaveAttribute('aria-disabled', 'false')
      expect(uploadMock).toHaveBeenCalledOnce()

      await user.click(uploadButton())
      expect(uploadMock).toHaveBeenCalledTimes(2)
    })

    it('explains a timeout without retrying by itself', async () => {
      const upload = controlledUpload()
      const { user, input, uploadButton } = setup()

      await user.upload(input, pdf())
      await user.click(uploadButton())
      upload.progress(1)
      await upload.fail(toApiError(timeoutFailure(), 'knowledge-base'))

      const alert = screen.getByRole('alert')
      expect(alert).toHaveTextContent(UPLOAD_TIMEOUT_MESSAGE)
      expect(alert).toHaveTextContent('The server may still have finished adding the document.')
      expectUnconfirmedTitle(alert)
      await act(async () => new Promise((resolve) => setTimeout(resolve, 20)))
      expect(uploadMock).toHaveBeenCalledOnce()
    })

    it('warns that the document may have been added after a gateway timeout during processing', async () => {
      const upload = controlledUpload()
      const { user, input, uploadButton } = setup()

      await user.upload(input, pdf())
      await user.click(uploadButton())
      upload.progress(1)
      await upload.fail(toApiError(httpFailure(504, '<html>504 Gateway Time-out</html>'), 'knowledge-base'))

      const alert = screen.getByRole('alert')
      expect(alert).toHaveTextContent('The knowledge base is temporarily unavailable. Please try again later.')
      expect(alert).toHaveTextContent(PROCESSING_INTERRUPTED_NOTE)
      expectUnconfirmedTitle(alert)
      expect(uploadMock).toHaveBeenCalledOnce()
    })

    it('does not add that note for a 502 or for a 504 before every byte was sent', async () => {
      for (const [status, progress] of [[502, 1], [504, 0.5]] as const) {
        uploadMock.mockReset()
        const upload = controlledUpload()
        const { user, input, uploadButton, view } = setup()

        await user.upload(input, pdf())
        await user.click(uploadButton())
        upload.progress(progress)
        await upload.fail(toApiError(httpFailure(status, '<html>gateway</html>'), 'knowledge-base'))

        expect(screen.getByRole('alert')).not.toHaveTextContent(PROCESSING_INTERRUPTED_NOTE)
        expect(screen.getByRole('alert')).toHaveTextContent('The document could not be added')
        view.unmount()
      }
    })

    it('warns that the document may have been added when the connection drops during processing', async () => {
      const upload = controlledUpload()
      const { user, input, uploadButton } = setup()

      await user.upload(input, pdf())
      await user.click(uploadButton())
      upload.progress(1)
      await upload.fail(toApiError(networkFailure(), 'knowledge-base'))

      expect(screen.getByRole('alert')).toHaveTextContent(PROCESSING_INTERRUPTED_NOTE)
      expectUnconfirmedTitle(screen.getByRole('alert'))
    })
  })

  describe('cancellation', () => {
    it('cancels while uploading, keeps the file and returns focus to Upload', async () => {
      const upload = controlledUpload()
      const { user, input, uploadButton, announcer } = setup()

      await user.upload(input, pdf())
      await user.click(uploadButton())
      upload.progress(0.3)
      await user.tab({ shift: true })
      expect(screen.getByRole('button', { name: 'Cancel' })).toHaveFocus()
      await user.keyboard('{Enter}')

      expect(upload.signal().aborted).toBe(true)
      expect(screen.getByText('Upload cancelled')).toBeInTheDocument()
      expect(screen.queryByText(PROCESSING_INTERRUPTED_NOTE)).not.toBeInTheDocument()
      expect(screen.queryByRole('alert')).not.toBeInTheDocument()
      expect(announcer()).toHaveTextContent('Upload cancelled.')
      expect(screen.getByTestId('selected-file')).toHaveTextContent('test-flood-guide.pdf')
      expect(uploadButton()).toHaveFocus()
      expect(input).toBeEnabled()
    })

    it('says the server may still add the document when cancelled during processing', async () => {
      const upload = controlledUpload()
      const { user, input, uploadButton } = setup()

      await user.upload(input, pdf())
      await user.click(uploadButton())
      upload.progress(1)
      await user.click(screen.getByRole('button', { name: 'Cancel' }))

      expect(screen.getByText('Upload cancelled')).toBeInTheDocument()
      expect(screen.getByText(PROCESSING_INTERRUPTED_NOTE)).toBeInTheDocument()
    })

    it('aborts the upload when the page is closed', async () => {
      const upload = controlledUpload()
      const { user, input, uploadButton, view } = setup()

      await user.upload(input, pdf())
      await user.click(uploadButton())
      view.unmount()

      expect(upload.signal().aborted).toBe(true)
    })
  })

  it('has one status live region; notices and progress are not extra live regions', async () => {
    const upload = controlledUpload()
    const { user, input, uploadButton, announcer } = setup()
    expect(screen.getAllByRole('status')).toEqual([announcer()])

    await user.upload(input, pdf())
    await user.click(uploadButton())
    upload.progress(0.5)
    expect(screen.getAllByRole('status')).toEqual([announcer()])
    expect(screen.getByText('For local development only').closest('[role], [aria-live]')).toBeNull()
  })
})
