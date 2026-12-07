import { apiRequest } from './client'
import type { AskRequest, AskResponse } from './types'

/** POST /api/ask – answer a question from the uploaded documents, with cited sources. */
export function askQuestion(request: AskRequest, signal?: AbortSignal): Promise<AskResponse> {
  return apiRequest<AskResponse>({ method: 'POST', url: '/api/ask', data: request, signal }, 'ai')
}
