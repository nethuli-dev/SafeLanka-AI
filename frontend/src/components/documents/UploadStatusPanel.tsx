import { CircleCheck, FileUp } from 'lucide-react'
import { Link } from 'react-router'

import type { UploadState } from '../../hooks/useDocumentUpload'
import { Notice } from '../ui/Notice'

/** Shown for a client timeout: the server may still have finished the work. */
export const UPLOAD_TIMEOUT_MESSAGE =
  'The upload took longer than 5 minutes, so the app stopped waiting. The server may still have finished adding the document. Before trying again, search for a phrase from it: if it was added, uploading it again will be rejected as a duplicate.'

/** Added when the connection failed, or a gateway gave up waiting, after every byte was sent. */
export const PROCESSING_INTERRUPTED_NOTE =
  'The file had already been sent, so the server may still have added the document. Search for a phrase from it before trying again.'

function count(value: number, one: string, many: string) {
  return `${value.toLocaleString()} ${value === 1 ? one : many}`
}

/** Short text for the live region. Progress percentages are not announced one by one. */
function announcementFor(state: UploadState): string {
  switch (state.phase) {
    case 'idle':
    case 'error': // the error notice is announced as an alert
      return ''
    case 'uploading':
      return `Uploading ${state.file.name}.`
    case 'processing':
      return 'Upload complete. The server is processing the document.'
    case 'cancelled':
      return 'Upload cancelled.'
    case 'success':
      return `Document added: ${count(state.response.total_pages, 'page', 'pages')}, ${count(state.response.total_chunks, 'text section', 'text sections')}.`
  }
}

function errorMessage(state: Extract<UploadState, { phase: 'error' }>): string {
  if (state.error.kind === 'timeout') return UPLOAD_TIMEOUT_MESSAGE
  // After every byte was sent, a dropped connection or a gateway timeout (504)
  // does not mean the server stopped: it may still store the document.
  if (state.stage === 'processing' && (state.error.kind === 'network' || state.error.status === 504)) {
    return `${state.error.message} ${PROCESSING_INTERRUPTED_NOTE}`
  }
  return state.error.message
}

function PanelContent({ state }: { state: UploadState }) {
  switch (state.phase) {
    case 'idle':
      return (
        <div className="flex flex-col items-center gap-2 rounded-lg border border-dashed border-slate-300 px-4 py-8 text-center text-sm text-slate-500">
          <FileUp aria-hidden="true" className="size-6 text-slate-400" />
          <p>Upload progress and the result will appear here.</p>
        </div>
      )

    case 'uploading': {
      const percent = state.progress === null ? null : Math.round(state.progress * 100)
      return (
        <div className="space-y-2 rounded-lg border border-brand-200 bg-brand-50 p-4 text-sm text-brand-900">
          <p id="upload-progress-label" className="font-semibold [overflow-wrap:anywhere]">
            Uploading {state.file.name}
          </p>
          {/* No value = indeterminate, when the browser does not know the total size. */}
          <progress
            aria-labelledby="upload-progress-label"
            max={100}
            {...(percent === null ? {} : { value: percent })}
            className="h-2 w-full accent-brand-700"
          />
          <p>{percent === null ? 'Sending the file…' : `${percent}% sent`}</p>
        </div>
      )
    }

    case 'processing':
      return (
        <div className="space-y-2 rounded-lg border border-brand-200 bg-brand-50 p-4 text-sm text-brand-900">
          <p id="upload-processing-label" className="font-semibold">
            Processing the document
          </p>
          <progress aria-labelledby="upload-processing-label" max={100} className="h-2 w-full accent-brand-700" />
          <p>
            The file was sent. The server is now reading the text, splitting it into sections and storing them for
            search. Large documents can take a few minutes. The server does not report progress for this step.
          </p>
        </div>
      )

    case 'cancelled':
      return (
        <Notice tone="info" title="Upload cancelled" announce={false}>
          <p>Your file is still selected, so you can upload it again when you are ready.</p>
          {state.stage === 'processing' && <p className="mt-2">{PROCESSING_INTERRUPTED_NOTE}</p>}
        </Notice>
      )

    case 'error':
      return (
        <Notice tone="error" title="The document could not be added">
          <p>{errorMessage(state)}</p>
          <p className="mt-1">Your file is still selected, so you can try again.</p>
        </Notice>
      )

    case 'success': {
      const { response } = state
      return (
        <div className="space-y-4 rounded-lg border border-emerald-300 bg-emerald-50 p-4 text-sm text-emerald-950">
          <p className="flex items-center gap-2 font-semibold">
            <CircleCheck aria-hidden="true" className="size-5 shrink-0" />
            Document added to the knowledge base
          </p>
          <dl className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-4 gap-y-1">
            <dt className="font-medium">File</dt>
            <dd className="[overflow-wrap:anywhere]">{response.filename}</dd>
            <dt className="font-medium">Pages</dt>
            <dd>{response.total_pages.toLocaleString()}</dd>
            <dt className="font-medium">Text sections created</dt>
            <dd>{response.total_chunks.toLocaleString()}</dd>
            <dt className="font-medium">Sections stored for search</dt>
            <dd>{response.stored_vectors.toLocaleString()}</dd>
          </dl>
          <p>
            You can now{' '}
            <Link to="/search" className="font-semibold underline underline-offset-2">
              search the documents
            </Link>{' '}
            or{' '}
            <Link to="/" className="font-semibold underline underline-offset-2">
              ask a question
            </Link>
            .
          </p>
        </div>
      )
    }
  }
}

/** Upload progress and result, with one live region for short announcements. */
export function UploadStatusPanel({ state }: { state: UploadState }) {
  return (
    <>
      <p role="status" aria-atomic="true" className="sr-only" data-testid="upload-announcer">
        {announcementFor(state)}
      </p>
      <PanelContent state={state} />
    </>
  )
}
