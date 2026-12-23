/**
 * Build-time check of VITE_API_BASE_URL for production builds.
 *
 * Used by vite.config.ts (a `vite build` in production mode stops with this
 * error) and kept free of `import.meta.env` and DOM APIs, so it runs in Node.
 * The development server and tests never call it: they keep the local
 * fallback in config.ts.
 */

export class ApiUrlConfigurationError extends Error {
  constructor(problem: string) {
    super(
      `VITE_API_BASE_URL ${problem} A production build needs the deployed backend's HTTPS address, ` +
        'for example VITE_API_BASE_URL=https://api.example.com (set it in the hosting provider\'s ' +
        'environment variables). For a local preview against a local backend, build with ' +
        '`npx vite build --mode local-preview` instead.',
    )
    this.name = 'ApiUrlConfigurationError'
  }
}

const LOOPBACK_HOSTS = new Set(['localhost', '0.0.0.0', '[::1]', '[::]'])

function isLoopback(hostname: string): boolean {
  const host = hostname.toLowerCase()
  return LOOPBACK_HOSTS.has(host) || host.endsWith('.localhost') || /^127(\.\d{1,3}){3}$/.test(host)
}

/**
 * Return the normalised production API base URL (trimmed, without trailing
 * slashes), or throw ApiUrlConfigurationError. The value itself is never put
 * in the message: it may have been mistyped with credentials in it.
 */
export function validateProductionApiBaseUrl(value: string | undefined): string {
  const trimmed = (value ?? '').trim().replace(/\/+$/, '')
  if (!trimmed) {
    throw new ApiUrlConfigurationError('is not set.')
  }
  if (/\s/.test(trimmed)) {
    throw new ApiUrlConfigurationError('must not contain spaces.')
  }

  let url: URL
  try {
    url = new URL(trimmed)
  } catch {
    throw new ApiUrlConfigurationError('is not a valid URL.')
  }

  if (url.protocol !== 'https:') {
    throw new ApiUrlConfigurationError('must use https:// (browsers block calls from an HTTPS site to http://).')
  }
  if (url.username || url.password) {
    throw new ApiUrlConfigurationError('must not contain a user name or password.')
  }
  if (url.search || url.hash || trimmed.includes('?') || trimmed.includes('#')) {
    throw new ApiUrlConfigurationError('must not contain a query string or fragment.')
  }
  if (!url.hostname || isLoopback(url.hostname)) {
    throw new ApiUrlConfigurationError('must name the deployed backend, not this computer (localhost).')
  }
  return trimmed
}
