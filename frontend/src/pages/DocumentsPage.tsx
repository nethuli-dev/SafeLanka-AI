import { useId, useRef, useState, type ChangeEvent, type DragEvent, type FormEvent } from 'react'
import { FileText, LoaderCircle, Upload, X } from 'lucide-react'

import { UPLOAD_MAX_PAGES } from '../api/types'
import { UploadStatusPanel } from '../components/documents/UploadStatusPanel'
import { Button } from '../components/ui/Button'
import { Card } from '../components/ui/Card'
import { Notice } from '../components/ui/Notice'
import { PageHeader } from '../components/ui/PageHeader'
import { useCancelFocusReturn } from '../hooks/useCancelFocusReturn'
import { useDocumentUpload } from '../hooks/useDocumentUpload'
import { cn } from '../lib/cn'
import { putFileInInput } from '../lib/fileInput'
import { formatFileSize, uploadProblem } from '../lib/uploadValidation'

export const NO_FILE_MESSAGE = 'Choose a PDF to upload first.'
export const ONE_FILE_MESSAGE = 'Drop one PDF at a time.'
export const ALREADY_ADDED_MESSAGE = 'This file has been added. Choose another PDF to upload.'

/**
 * Documents page: add a PDF to the knowledge base with POST /api/documents/upload.
 *
 * Shown only when VITE_ENABLE_DOCUMENT_UPLOAD is "true". That flag hides the
 * page; it does not protect the upload API, which has no authentication yet.
 * The backend has no endpoint to list, delete or download documents, so this
 * page only uploads.
 */
export function DocumentsPage() {
  const [file, setFile] = useState<File | null>(null)
  const [fileError, setFileError] = useState<string | null>(null)
  const [dragging, setDragging] = useState(false)
  const inputRef = useRef<HTMLInputElement>(null)
  const { state, upload, cancel, reset, busy } = useDocumentUpload()
  const { submitRef, cancelFocusProps } = useCancelFocusReturn(busy)
  const inputId = useId()
  const rulesId = useId()
  const selectedId = useId()
  const fileErrorId = useId()

  function choose(next: File | null) {
    if (busy) return
    reset()
    setFile(next)
    setFileError(next ? uploadProblem(next) : null)
  }

  function handleInput(event: ChangeEvent<HTMLInputElement>) {
    choose(event.target.files?.[0] ?? null)
  }

  function handleDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault()
    setDragging(false)
    if (busy) return
    const dropped = event.dataTransfer.files
    if (dropped.length > 1) {
      setFileError(ONE_FILE_MESSAGE)
      return
    }
    if (dropped.length === 1) {
      // Choosing a file never starts the upload; only the Upload button does.
      putFileInInput(inputRef.current, dropped[0])
      choose(dropped[0])
    }
  }

  // After a successful upload the same file would only be rejected as a duplicate.
  const uploaded = state.phase === 'success' && state.file === file

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy) return
    if (uploaded) {
      setFileError(ALREADY_ADDED_MESSAGE)
      return
    }
    if (!file) {
      setFileError(NO_FILE_MESSAGE)
      return
    }
    const problem = uploadProblem(file)
    setFileError(problem)
    if (problem) return
    void upload(file)
  }

  return (
    <>
      <title>Add documents · SafeLanka AI</title>

      <PageHeader
        title="Add documents"
        description="Add PDF documents to the knowledge base so their content can be searched and used to answer questions. Only add documents from trusted disaster-preparedness sources."
      />

      <Notice tone="warning" title="For local development only" announce={false} className="mb-6">
        Uploading is not protected by sign-in yet: anyone who can reach the server can add documents. Keep this page
        turned off on any public site until sign-in and permissions are added.
      </Notice>

      {/* minmax(0,1fr): the file input has a fixed minimum width that must not widen the page on phones. */}
      <div className="grid grid-cols-[minmax(0,1fr)] gap-6 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <Card aria-labelledby="upload-heading">
          <h2 id="upload-heading" className="text-base font-semibold text-slate-900">
            Upload a PDF
          </h2>
          <ul id={rulesId} className="mt-3 list-disc space-y-1 pl-5 text-sm text-slate-700">
            <li>PDF files only, up to 15 MB and {UPLOAD_MAX_PAGES} pages.</li>
            <li>The PDF must contain selectable text. Scanned PDFs are not supported yet.</li>
            <li>Password-protected PDFs are not supported.</li>
            <li>A PDF that is already in the knowledge base is rejected as a duplicate.</li>
          </ul>

          <form noValidate onSubmit={handleSubmit} className="mt-5 space-y-4">
            <div
              onDragOver={(event) => {
                event.preventDefault()
                if (!busy) setDragging(true)
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={handleDrop}
              data-testid="upload-dropzone"
              className={cn(
                'rounded-lg border-2 border-dashed p-5 text-center transition-colors',
                dragging ? 'border-brand-600 bg-brand-50' : 'border-slate-300 bg-slate-50',
              )}
            >
              <FileText aria-hidden="true" className="mx-auto size-8 text-brand-700" />
              <label htmlFor={inputId} className="mt-2 block text-sm font-semibold text-slate-900">
                Choose a PDF
              </label>
              <input
                ref={inputRef}
                id={inputId}
                type="file"
                accept=".pdf,application/pdf"
                disabled={busy}
                onChange={handleInput}
                aria-describedby={[rulesId, file && selectedId, fileError && fileErrorId].filter(Boolean).join(' ')}
                aria-invalid={fileError !== null}
                className="mx-auto mt-2 block max-w-full text-sm text-slate-700 file:mr-3 file:rounded-lg file:border-0 file:bg-brand-700 file:px-3 file:py-2 file:text-sm file:font-semibold file:text-white hover:file:bg-brand-800 disabled:opacity-60"
              />
              <p className="mt-2 text-sm text-slate-600">or drag and drop a PDF here</p>
            </div>

            {file && (
              // One text node: it is also the input's description, and a screen reader must not run "Selected:" into the name.
              <p id={selectedId} className="text-sm text-slate-700 [overflow-wrap:anywhere]" data-testid="selected-file">
                {`Selected: ${file.name} (${formatFileSize(file.size)})`}
              </p>
            )}

            {fileError && (
              <p id={fileErrorId} role="alert" className="text-sm font-medium text-red-700">
                {fileError}
              </p>
            )}

            <div className="flex flex-wrap items-center justify-end gap-2">
              {busy && (
                <Button variant="secondary" onClick={cancel} {...cancelFocusProps}>
                  <X aria-hidden="true" className="size-4" />
                  Cancel
                </Button>
              )}
              {/* aria-disabled, not disabled: the button keeps keyboard focus during the upload. */}
              <Button ref={submitRef} type="submit" aria-disabled={busy || uploaded}>
                {busy ? (
                  <LoaderCircle aria-hidden="true" className="size-4 motion-safe:animate-spin" />
                ) : (
                  <Upload aria-hidden="true" className="size-4" />
                )}
                {busy ? 'Uploading…' : 'Upload'}
              </Button>
            </div>
          </form>
        </Card>

        <Card aria-labelledby="upload-status-heading">
          <h2 id="upload-status-heading" className="mb-4 text-base font-semibold text-slate-900">
            Upload status
          </h2>
          <UploadStatusPanel state={state} />
        </Card>
      </div>
    </>
  )
}
