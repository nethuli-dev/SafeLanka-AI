import { defineConfig, type Plugin } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

import { validateProductionApiBaseUrl } from './src/lib/apiUrlValidation.ts'

/**
 * Stop a production build whose VITE_API_BASE_URL is missing or not a public
 * HTTPS URL: without it the built site would call http://127.0.0.1:8000 on
 * each visitor's own computer. Runs for `vite build` in "production" mode only
 * (what `npm run build` and Vercel run); the dev server, `vite preview`,
 * Vitest and `vite build --mode local-preview` keep the local fallback.
 */
function requireProductionApiUrl(): Plugin {
  return {
    name: 'safelanka:require-production-api-url',
    apply: 'build',
    configResolved(config) {
      if (config.mode === 'production') {
        validateProductionApiBaseUrl(config.env.VITE_API_BASE_URL)
      }
    },
  }
}

export default defineConfig({
  plugins: [react(), tailwindcss(), requireProductionApiUrl()],
})
