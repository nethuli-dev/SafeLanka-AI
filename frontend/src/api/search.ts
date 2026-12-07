import { apiRequest } from './client'
import type { SearchRequest, SearchResponse } from './types'

/** POST /api/search – passages from the uploaded documents that best match the query. */
export function searchKnowledgeBase(request: SearchRequest, signal?: AbortSignal): Promise<SearchResponse> {
  return apiRequest<SearchResponse>({ method: 'POST', url: '/api/search', data: request, signal }, 'knowledge-base')
}
