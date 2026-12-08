import { describe, expect, it, vi } from 'vitest'

import { httpFailure } from '../test/axiosErrors'
import { askQuestion } from './ask'
import { apiClient } from './client'
import { ApiError, SERVICE_UNAVAILABLE_MESSAGE } from './errors'
import type { AskResponse } from './types'

const RESPONSE: AskResponse = {
  answer: 'Test answer [1].',
  status: 'answered',
  sources: [{ source_id: 1, filename: 'test-guide.pdf', page_number: 2, document_id: 'test-doc', cited: true }],
  source_ids: [1],
  model: 'test-model',
  citation_status: 'valid',
  cited_source_ids: [1],
  invalid_citations: [],
}

describe('askQuestion', () => {
  it('posts the question to /api/ask through the shared client and returns the body', async () => {
    const request = vi.spyOn(apiClient, 'request').mockResolvedValue({ data: RESPONSE })
    const controller = new AbortController()

    await expect(askQuestion({ question: 'What should I do in a flood?' }, controller.signal)).resolves.toEqual(RESPONSE)

    expect(request).toHaveBeenCalledOnce()
    expect(request).toHaveBeenCalledWith({
      method: 'POST',
      url: '/api/ask',
      data: { question: 'What should I do in a flood?' },
      signal: controller.signal,
    })
  })

  it('rejects with an ApiError', async () => {
    vi.spyOn(apiClient, 'request').mockRejectedValue(
      httpFailure(503, { detail: 'Gemini AI is not configured on the server: GEMINI_API_KEY is not set.' }),
    )

    const failure = askQuestion({ question: 'Flood?' })
    await expect(failure).rejects.toBeInstanceOf(ApiError)
    await expect(failure).rejects.toMatchObject({ status: 503, message: SERVICE_UNAVAILABLE_MESSAGE })
  })

  it.each([
    [502, 'The AI service could not complete the request. Please try again.'],
    [503, 'The AI service is temporarily unavailable. Please try again later.'],
    [504, 'The AI service took too long to respond. Please try again.'],
  ])('reports HTTP %i as an AI-service problem, without the server text', async (status, message) => {
    vi.spyOn(apiClient, 'request').mockRejectedValue(httpFailure(status, '<html>upstream qdrant:6333 error</html>'))
    await expect(askQuestion({ question: 'Flood?' })).rejects.toMatchObject({ status, message })
  })
})
