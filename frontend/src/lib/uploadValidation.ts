import { UPLOAD_MAX_BYTES } from '../api/types'

/**
 * Checks made before uploading, matching the backend's first checks
 * (backend/app/api/documents.py). They only avoid a pointless upload: the
 * backend still checks the file itself (PDF signature, pages, encryption,
 * selectable text, duplicates).
 */
export function uploadProblem(file: Pick<File, 'name' | 'size'>): string | null {
  // The backend keeps only the last path segment and requires a ".pdf" name longer than ".pdf".
  const name = file.name.replace(/\\/g, '/').split('/').pop() ?? ''
  if (name.length <= 4 || !name.toLowerCase().endsWith('.pdf')) {
    return 'Only PDF files can be uploaded. Choose a file ending in .pdf.'
  }
  if (file.size === 0) {
    return 'This file is empty. Choose a PDF that contains text.'
  }
  if (file.size > UPLOAD_MAX_BYTES) {
    const size = formatFileSize(file.size)
    // A file just over the limit still rounds to "15 MB", so do not print a size that looks allowed.
    return size === '15 MB'
      ? 'This file is just over the 15 MB limit. Choose a smaller PDF.'
      : `This file is ${size}, which is over the 15 MB limit. Choose a smaller PDF.`
  }
  return null
}

/** A file size for people: bytes, KB or MB (1 MB = 1024 × 1024 bytes, as the backend counts). */
export function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} ${bytes === 1 ? 'byte' : 'bytes'}`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1).replace(/\.0$/, '')} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1).replace(/\.0$/, '')} MB`
}
