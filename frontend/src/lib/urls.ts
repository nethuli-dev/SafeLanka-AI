/**
 * Return `value` if it is a safe external link (an absolute https: URL), else null.
 *
 * The /api/ask response has no URL fields today, so the UI renders no
 * external source links. This guards any URL the backend may return later:
 * javascript:, data:, http: and every other scheme are rejected, and URLs are
 * never built from filenames or document IDs.
 */
export function safeExternalUrl(value: unknown): string | null {
  if (typeof value !== 'string') return null
  const trimmed = value.trim()
  if (!trimmed) return null
  try {
    const url = new URL(trimmed)
    if (url.protocol !== 'https:' || !url.hostname || url.username || url.password) return null
    return url.href
  } catch {
    return null
  }
}
