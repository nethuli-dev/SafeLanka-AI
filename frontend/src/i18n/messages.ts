import type { Language } from './languages'
import { en } from './messages/en'
import { si } from './messages/si'
import { ta } from './messages/ta'

/**
 * Typed dictionaries without a dependency.
 *
 * - `Messages` is the shape of the English dictionary (strings, or functions
 *   for text with numbers). Code reads text as `messages.section.key`, so a
 *   misspelt key is a TypeScript error.
 * - Sinhala and Tamil are `PartialMessages`, checked with `satisfies`: a key
 *   that does not exist in English is a TypeScript error, and a missing key
 *   falls back to the English text at runtime (`resolveMessages`).
 */
type Widen<T> = T extends string
  ? string
  : T extends (...args: infer A) => infer R
    ? (...args: A) => R
    : { [K in keyof T]: Widen<T[K]> }

export type Messages = Widen<typeof en>

type DeepPartial<T> = T extends string | ((...args: never[]) => unknown)
  ? T
  : { [K in keyof T]?: DeepPartial<T[K]> }

export type PartialMessages = DeepPartial<Messages>

const DICTIONARIES: Record<Language, PartialMessages> = { en, si, ta }

function isPlainObject(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

/**
 * Every key of `base`, taking the value from `override` when it has a usable
 * one of the same kind (a non-empty string, a function, or a nested section).
 * Keys only in `override` are ignored.
 */
export function mergeWithFallback<T>(base: T, override: unknown): T {
  if (!isPlainObject(base)) {
    if (typeof base === 'string') {
      return (typeof override === 'string' && override.trim() !== '' ? override : base) as T
    }
    if (typeof base === 'function') {
      return (typeof override === 'function' ? override : base) as T
    }
    return base
  }
  const source = isPlainObject(override) ? override : {}
  const result: Record<string, unknown> = {}
  for (const key of Object.keys(base)) {
    result[key] = mergeWithFallback((base as Record<string, unknown>)[key], source[key])
  }
  return result as T
}

const resolved = new Map<Language, Messages>()

/** The complete dictionary for `language`, with English for any missing key. */
export function resolveMessages(language: Language): Messages {
  let messages = resolved.get(language)
  if (!messages) {
    messages = mergeWithFallback<Messages>(en, DICTIONARIES[language])
    resolved.set(language, messages)
  }
  return messages
}
