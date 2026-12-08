import { describe, expect, it, vi } from 'vitest'

import { httpFailure } from '../test/axiosErrors'
import { apiClient } from './client'
import { ApiError, KNOWLEDGE_BASE_UNAVAILABLE_MESSAGE } from './errors'
import { searchKnowledgeBase } from './search'
import type { SearchResponse } from './types'

const RESPONSE: SearchResponse = {
  query: 'flood',
  top_k: 3,
  total_results: 1,
  results: [{ text: 'Test passage.', filename: 'test.pdf', page_number: 2, document_id: 'd', chunk_id: 'c', score: 0.8 }],
  message: 'Search completed successfully.',
}

describe('searchKnowledgeBase', () => {
  it('posts the query and top_k to /api/search through the shared client', async () => {
    const request = vi.spyOn(apiClient, 'request').mockResolvedValue({ data: RESPONSE })
    const controller = new AbortController()

    await expect(searchKnowledgeBase({ query: 'flood', top_k: 3 }, controller.signal)).resolves.toEqual(RESPONSE)

    expect(request).toHaveBeenCalledOnce()
    expect(request).toHaveBeenCalledWith({
      method: 'POST',
      url: '/api/search',
      data: { query: 'flood', top_k: 3 },
      signal: controller.signal,
    })
  })

  it('reports a 503 as the knowledge base being unavailable', async () => {
    vi.spyOn(apiClient, 'request').mockRejectedValue(
      httpFailure(503, { detail: 'The knowledge base is temporarily unavailable.' }),
    )
    const failure = searchKnowledgeBase({ query: 'flood' })
    await expect(failure).rejects.toBeInstanceOf(ApiError)
    await expect(failure).rejects.toMatchObject({ status: 503, message: KNOWLEDGE_BASE_UNAVAILABLE_MESSAGE })
  })

  it.each([502, 503, 504])('reports HTTP %i as the knowledge base being unavailable', async (status) => {
    vi.spyOn(apiClient, 'request').mockRejectedValue(httpFailure(status, '<html>upstream 10.0.0.12 error</html>'))
    await expect(searchKnowledgeBase({ query: 'flood' })).rejects.toMatchObject({
      status,
      message: KNOWLEDGE_BASE_UNAVAILABLE_MESSAGE,
    })
  })
})
