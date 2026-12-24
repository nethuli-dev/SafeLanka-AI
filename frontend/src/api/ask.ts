import { apiRequest } from './client'
import { parseAskResponse } from './responses'
import type { AskRequest, AskResponse } from './types'

/** POST /api/ask – answer a question from the uploaded documents, with cited sources. */
export async function askQuestion(request: AskRequest, signal?: AbortSignal): Promise<AskResponse> {
  // An unreadable body (HTTP 200 with nothing usable) becomes an ApiError, never a result.
  return parseAskResponse(await apiRequest<unknown>({ method: 'POST', url: '/api/ask', data: request, signal }, 'ai'))
}
