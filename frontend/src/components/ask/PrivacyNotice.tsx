import { useId } from 'react'

import { useI18n } from '../../i18n/useI18n'
import { Notice } from '../ui/Notice'

/**
 * Says, before a question is sent, that it goes to Google Gemini and what not
 * to include. Shown in every language and cannot be dismissed.
 * `doNotShareId` lets the question box use that sentence as its description.
 */
export function PrivacyNotice({ doNotShareId, className }: { doNotShareId?: string; className?: string }) {
  const t = useI18n().messages.privacy
  const titleId = useId()

  return (
    <section aria-labelledby={titleId} className={className}>
      <Notice tone="quiet" announce={false}>
        <div className="space-y-2 break-words">
          <h2 id={titleId} className="font-semibold text-ink">
            {t.title}
          </h2>
          <p>{t.sentToGoogle}</p>
          <p>{t.googleUse}</p>
          <p id={doNotShareId} className="font-semibold text-ink">
            {t.doNotShare}
          </p>
          <p>{t.translations}</p>
        </div>
      </Notice>
    </section>
  )
}
