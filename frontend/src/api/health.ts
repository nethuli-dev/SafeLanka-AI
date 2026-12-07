import { apiRequest } from './client'
import type { HealthResponse } from './types'

/** GET /health – liveness check (does not check Qdrant or Gemini). */
export function getHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return apiRequest<HealthResponse>({ method: 'GET', url: '/health', signal, timeout: 10_000 })
}
