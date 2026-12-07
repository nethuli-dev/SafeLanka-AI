/**
 * Optional features switched on with build-time VITE_ variables.
 *
 * Read when called (not at import), so tests can change the environment.
 */

/** Only the exact text "true" (any case, surrounding spaces ignored) turns a flag on. */
export function parseFlag(value: string | boolean | undefined): boolean {
  return typeof value === 'string' ? value.trim().toLowerCase() === 'true' : value === true
}

/**
 * Whether the Documents (upload) page is available: VITE_ENABLE_DOCUMENT_UPLOAD.
 *
 * This only hides the page and its navigation link. It is not a security
 * control: the upload API itself has no authentication yet, so it must not be
 * exposed on a public deployment (roadmap Phase 5H).
 */
export function isDocumentUploadEnabled(): boolean {
  return parseFlag(import.meta.env?.VITE_ENABLE_DOCUMENT_UPLOAD)
}
