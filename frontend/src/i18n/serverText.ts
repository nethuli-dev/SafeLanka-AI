import type { ApiError } from '../api/errors'
import type { AskStatus } from '../api/types'
import type { Language } from './languages'
import type { Messages } from './messages'
import { en } from './messages/en'

/**
 * Text that comes from the backend, shown in the selected language.
 *
 * The backend sends fixed English messages. A translation is used only when
 * the backend text is exactly one we know; anything else is shown as the
 * server sent it, so a changed or new server message is never replaced by a
 * translation that might say something different.
 */

type NotAnsweredStatus = keyof typeof en.answer.statusMessages

function isNotAnsweredStatus(status: AskStatus | string): status is NotAnsweredStatus {
  return Object.hasOwn(en.answer.statusMessages, status)
}

/** The fixed message for a status with no answer (backend QA_MESSAGES), in the selected language. */
export function localizeStatusMessage(status: AskStatus, backendText: string, language: Language, messages: Messages): string {
  if (language === 'en' || !isNotAnsweredStatus(status)) return backendText
  return backendText.trim() === en.answer.statusMessages[status] ? messages.answer.statusMessages[status] : backendText
}

const PAGE_LIMIT_PATTERN = /^PDF exceeds the maximum of (\d+) pages\.$/

/** A known backend upload error detail (backend documents.py, pdf_service.py) in the selected language, or null. */
export function localizeServerDetail(detail: string, messages: Messages): string | null {
  const text = detail.trim()
  const pages = PAGE_LIMIT_PATTERN.exec(text)
  if (pages) return messages.serverMessages.tooManyPages(Number(pages[1]))
  for (const key of Object.keys(en.serverMessages) as (keyof typeof en.serverMessages)[]) {
    const english = en.serverMessages[key]
    if (typeof english === 'string' && english === text) return messages.serverMessages[key] as string
  }
  return null
}

/**
 * The user-facing message of a failed request in the selected language.
 * English shows the message exactly as before; other languages translate the
 * fixed message by its code, and the server's own 4xx text when it is known.
 * An unknown server text becomes a general translated message, never raw
 * English in a Sinhala or Tamil page.
 */
export function localizeApiError(error: ApiError, language: Language, messages: Messages): string {
  if (language === 'en') return error.message
  if (error.code === 'server_detail') {
    return localizeServerDetail(error.message, messages) ?? messages.errors.requestRejected
  }
  return messages.errors[error.code]
}
