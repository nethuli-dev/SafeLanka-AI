import { useI18n } from '../../i18n/useI18n'
import { Notice } from './Notice'

/**
 * Says that the Sinhala or Tamil text is a machine-assisted draft and, with
 * `answers`, that AI answers in that language may come from English-language
 * documents and are not reviewed by native-speaking specialists. Not shown in
 * English.
 */
export function TranslationNotice({ answers = false, className }: { answers?: boolean; className?: string }) {
  const { language, messages } = useI18n()
  if (language === 'en') return null

  return (
    <Notice tone="info" title={messages.translationNotice.title} announce={false} className={className}>
      <p>{messages.translationNotice.interface}</p>
      {answers && <p className="mt-2">{messages.translationNotice.answers}</p>}
    </Notice>
  )
}
