import { UPLOAD_MAX_BYTES } from '../api/types'
import type { Messages } from '../i18n/messages'
import { en } from '../i18n/messages/en'

/** A problem found before uploading; described in the selected language by `describeUploadProblem`. */
export type UploadProblem =
  | { kind: 'notPdf' }
  | { kind: 'empty' }
  | { kind: 'justOverLimit' }
  | { kind: 'overLimit'; size: number }

/**
 * Checks made before uploading, matching the backend's first checks
 * (backend/app/api/documents.py). They only avoid a pointless upload: the
 * backend still checks the file itself (PDF signature, pages, encryption,
 * selectable text, duplicates).
 */
export function findUploadProblem(file: Pick<File, 'name' | 'size'>): UploadProblem | null {
  // The backend keeps only the last path segment and requires a ".pdf" name longer than ".pdf".
  const name = file.name.replace(/\\/g, '/').split('/').pop() ?? ''
  if (name.length <= 4 || !name.toLowerCase().endsWith('.pdf')) return { kind: 'notPdf' }
  if (file.size === 0) return { kind: 'empty' }
  if (file.size > UPLOAD_MAX_BYTES) {
    // A file just over the limit still rounds to "15 MB", so do not print a size that looks allowed.
    return formatFileSize(file.size) === '15 MB' ? { kind: 'justOverLimit' } : { kind: 'overLimit', size: file.size }
  }
  return null
}

export function describeUploadProblem(problem: UploadProblem, messages: Messages): string {
  const t = messages.uploadValidation
  switch (problem.kind) {
    case 'notPdf':
      return t.notPdf
    case 'empty':
      return t.empty
    case 'justOverLimit':
      return t.justOverLimit
    case 'overLimit':
      return t.overLimit(formatFileSize(problem.size, messages))
  }
}

/** The problem with a file in English, or null if it may be uploaded. */
export function uploadProblem(file: Pick<File, 'name' | 'size'>): string | null {
  const problem = findUploadProblem(file)
  return problem && describeUploadProblem(problem, en)
}

/**
 * A file size for people: bytes, KB or MB (1 MB = 1024 × 1024 bytes, as the
 * backend counts). KB and MB are written the same in every language.
 */
export function formatFileSize(bytes: number, messages: Messages = en): string {
  if (bytes < 1024) return messages.uploadValidation.bytes(bytes)
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1).replace(/\.0$/, '')} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1).replace(/\.0$/, '')} MB`
}
