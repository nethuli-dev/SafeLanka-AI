import { apiRequest } from './client'
import { parseSearchResponse } from './responses'
import type { SearchRequest, SearchResponse } from './types'

/** POST /api/search – passages from the uploaded documents that best match the query. */
export async function searchKnowledgeBase(request: SearchRequest, signal?: AbortSignal): Promise<SearchResponse> {
  return parseSearchResponse(
    await apiRequest<unknown>({ method: 'POST', url: '/api/search', data: request, signal }, 'knowledge-base'),
  )
}
