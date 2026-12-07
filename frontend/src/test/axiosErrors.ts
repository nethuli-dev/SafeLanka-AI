import { AxiosError, AxiosHeaders, CanceledError, type InternalAxiosRequestConfig } from 'axios'

/** Errors shaped exactly as axios produces them, for feeding through toApiError. */

const config = { headers: new AxiosHeaders() } as InternalAxiosRequestConfig

export function httpFailure(status: number, data: unknown): AxiosError {
  return new AxiosError(`Request failed with status code ${status}`, 'ERR_BAD_RESPONSE', config, {}, {
    status,
    statusText: '',
    data,
    headers: {},
    config,
  })
}

export function timeoutFailure(): AxiosError {
  return new AxiosError('timeout of 60000ms exceeded', 'ECONNABORTED', config, {})
}

export function networkFailure(): AxiosError {
  return new AxiosError('Network Error', 'ERR_NETWORK', config, {})
}

export function cancelFailure(): CanceledError<unknown> {
  return new CanceledError(undefined, undefined, config)
}
