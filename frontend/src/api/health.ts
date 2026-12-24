import { apiRequest } from './client'
import { parseHealthResponse } from './responses'
import type { HealthResponse } from './types'

/** GET /health – liveness check (does not check Qdrant or Gemini). Any other reply counts as unavailable. */
export async function getHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return parseHealthResponse(await apiRequest<unknown>({ method: 'GET', url: '/health', signal, timeout: 10_000 }))
}
