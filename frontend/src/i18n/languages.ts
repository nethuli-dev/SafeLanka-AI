/**
 * The interface languages. Native names are shown to users exactly as written
 * here, in every language, so speakers can always find their own language.
 */
export type Language = 'en' | 'si' | 'ta'

export interface LanguageOption {
  code: Language
  /** The language's own name for itself (never translated). */
  nativeName: string
}

export const LANGUAGES: readonly LanguageOption[] = [
  { code: 'en', nativeName: 'English' },
  { code: 'si', nativeName: 'සිංහල' },
  { code: 'ta', nativeName: 'தமிழ்' },
]

export const DEFAULT_LANGUAGE: Language = 'en'

/** localStorage key for the user's choice. */
export const LANGUAGE_STORAGE_KEY = 'safelanka.language'

export function isLanguage(value: unknown): value is Language {
  return LANGUAGES.some((option) => option.code === value)
}
