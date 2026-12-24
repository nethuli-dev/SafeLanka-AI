import { CircleCheck, FileUp } from 'lucide-react'
import { Link } from 'react-router'

import type { UploadState } from '../../hooks/useDocumentUpload'
import type { Language } from '../../i18n/languages'
import type { Messages } from '../../i18n/messages'
import { en } from '../../i18n/messages/en'
import { localizeApiError } from '../../i18n/serverText'
import { useI18n } from '../../i18n/useI18n'
import { Notice } from '../ui/Notice'

/** Shown for a client timeout: the server may still have finished the work (English; the panel shows the selected language). */
export const UPLOAD_TIMEOUT_MESSAGE = en.uploadStatus.timeout

/** Added when the connection failed, or a gateway gave up waiting, after every byte was sent. */
export const PROCESSING_INTERRUPTED_NOTE = en.uploadStatus.processingInterrupted

/** Short text for the live region. Progress percentages are not announced one by one. */
function announcementFor(state: UploadState, messages: Messages): string {
  const announce = messages.uploadStatus.announce
  switch (state.phase) {
    case 'idle':
    case 'error': // the error notice is announced as an alert
      return ''
    case 'uploading':
      return announce.uploading(state.file.name)
    case 'processing':
      return announce.processing
    case 'cancelled':
      return announce.cancelled
    case 'success': {
      const { total_pages: pages, total_chunks: sections } = state.response
      return announce.success(
        announce.pages(pages, pages.toLocaleString()),
        announce.sections(sections, sections.toLocaleString()),
      )
    }
  }
}

function errorMessage(state: Extract<UploadState, { phase: 'error' }>, language: Language, messages: Messages): string {
  if (state.error.kind === 'timeout') return messages.uploadStatus.timeout
  const message = localizeApiError(state.error, language, messages)
  // After every byte was sent, a dropped connection or a gateway timeout (504)
  // does not mean the server stopped: it may still store the document.
  if (state.stage === 'processing' && (state.error.kind === 'network' || state.error.status === 504)) {
    return `${message} ${messages.uploadStatus.processingInterrupted}`
  }
  return message
}

function PanelContent({ state }: { state: UploadState }) {
  const { language, messages } = useI18n()
  const t = messages.uploadStatus
  switch (state.phase) {
    case 'idle':
      return (
        <div className="flex flex-col items-center gap-2 rounded-xl border border-dashed border-slate-300 bg-slate-50/60 px-4 py-8 text-center text-sm text-slate-500">
          <FileUp aria-hidden="true" className="size-6 text-slate-400" />
          <p>{t.idle}</p>
        </div>
      )

    case 'uploading': {
      const percent = state.progress === null ? null : Math.round(state.progress * 100)
      return (
        <div className="space-y-2 rounded-lg border border-brand-200 bg-brand-50 p-4 text-sm text-brand-900">
          <p id="upload-progress-label" className="font-semibold [overflow-wrap:anywhere]">
            {t.uploading(state.file.name)}
          </p>
          {/* No value = indeterminate, when the browser does not know the total size. */}
          <progress
            aria-labelledby="upload-progress-label"
            max={100}
            {...(percent === null ? {} : { value: percent })}
            className="h-2 w-full accent-brand-700"
          />
          <p>{percent === null ? t.sending : t.percentSent(percent)}</p>
        </div>
      )
    }

    case 'processing':
      return (
        <div className="space-y-2 rounded-lg border border-brand-200 bg-brand-50 p-4 text-sm text-brand-900">
          <p id="upload-processing-label" className="font-semibold">
            {t.processingTitle}
          </p>
          <progress aria-labelledby="upload-processing-label" max={100} className="h-2 w-full accent-brand-700" />
          <p>{t.processingBody}</p>
        </div>
      )

    case 'cancelled':
      return (
        <Notice tone="info" title={t.cancelledTitle} announce={false}>
          <p>{t.cancelledBody}</p>
          {state.stage === 'processing' && <p className="mt-2">{t.processingInterrupted}</p>}
        </Notice>
      )

    case 'error':
      return (
        <Notice tone="error" title={t.errorTitle}>
          <p>{errorMessage(state, language, messages)}</p>
          <p className="mt-1">{t.errorKept}</p>
        </Notice>
      )

    case 'success': {
      const { response } = state
      return (
        <div className="space-y-4 rounded-lg border border-emerald-300 bg-emerald-50 p-4 text-sm text-emerald-950">
          <p className="flex items-center gap-2 font-semibold">
            <CircleCheck aria-hidden="true" className="size-5 shrink-0" />
            {t.successTitle}
          </p>
          <dl className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-4 gap-y-1">
            <dt className="font-medium">{t.file}</dt>
            <dd className="[overflow-wrap:anywhere]">{response.filename}</dd>
            <dt className="font-medium">{t.pages}</dt>
            <dd>{response.total_pages.toLocaleString()}</dd>
            <dt className="font-medium">{t.sectionsCreated}</dt>
            <dd>{response.total_chunks.toLocaleString()}</dd>
            <dt className="font-medium">{t.sectionsStored}</dt>
            <dd>{response.stored_vectors.toLocaleString()}</dd>
          </dl>
          <p>
            {t.nextBefore}
            <Link to="/search" className="font-semibold underline underline-offset-2">
              {t.nextSearch}
            </Link>
            {t.nextBetween}
            <Link to="/" className="font-semibold underline underline-offset-2">
              {t.nextAsk}
            </Link>
            {t.nextAfter}
          </p>
        </div>
      )
    }
  }
}

/** Upload progress and result, with one live region for short announcements. */
export function UploadStatusPanel({ state }: { state: UploadState }) {
  const { messages } = useI18n()
  return (
    <>
      <p role="status" aria-atomic="true" className="sr-only" data-testid="upload-announcer">
        {announcementFor(state, messages)}
      </p>
      <PanelContent state={state} />
    </>
  )
}
