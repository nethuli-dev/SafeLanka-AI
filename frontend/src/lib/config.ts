/** Used when VITE_API_BASE_URL is not set: the local FastAPI development server. */
export const DEFAULT_API_BASE_URL = 'http://127.0.0.1:8000'

/** Trim the configured URL and drop trailing slashes; fall back to the local default. */
export function resolveApiBaseUrl(value: string | undefined): string {
  const trimmed = (value ?? '').trim().replace(/\/+$/, '')
  return trimmed || DEFAULT_API_BASE_URL
}

// `?.` keeps this module loadable outside Vite (e.g. plain Node), where import.meta.env is undefined.
export const API_BASE_URL = resolveApiBaseUrl(import.meta.env?.VITE_API_BASE_URL)
