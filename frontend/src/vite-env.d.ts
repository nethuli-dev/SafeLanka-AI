/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Backend base URL, e.g. http://127.0.0.1:8000. Public: never put secrets in VITE_ variables. */
  readonly VITE_API_BASE_URL?: string
  /**
   * "true" shows the Documents (upload) page. Off by default. Not a security
   * control: the upload API has no authentication yet.
   */
  readonly VITE_ENABLE_DOCUMENT_UPLOAD?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
