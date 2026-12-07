import axios, { type AxiosRequestConfig } from 'axios'

import { API_BASE_URL } from '../lib/config'
import { toApiError, type ApiService } from './errors'

/**
 * Generous default: the first question after a server restart also loads the
 * embedding model, and Gemini itself may take up to 30 seconds.
 */
export const DEFAULT_TIMEOUT_MS = 60_000

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: DEFAULT_TIMEOUT_MS,
  headers: { Accept: 'application/json' },
})

/**
 * Send a request and return the response body; every failure becomes an ApiError.
 *
 * `service` names what the endpoint depends on, so an HTTP 503 is described
 * accurately ("ai" for /api/ask, "knowledge-base" for search and upload).
 */
export async function apiRequest<T>(config: AxiosRequestConfig, service: ApiService = 'ai'): Promise<T> {
  try {
    const response = await apiClient.request<T>(config)
    return response.data
  } catch (error) {
    throw toApiError(error, service)
  }
}
