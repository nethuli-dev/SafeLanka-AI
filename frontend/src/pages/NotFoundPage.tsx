import { ArrowLeft, Compass } from 'lucide-react'

import { ButtonLink } from '../components/ui/Button'
import { useI18n } from '../i18n/useI18n'

export function NotFoundPage() {
  const { messages } = useI18n()
  const t = messages.notFound
  return (
    <>
      <title>{messages.common.pageTitle(t.pageTitle)}</title>
      <div className="mx-auto max-w-lg py-12 text-center">
        <Compass aria-hidden="true" className="mx-auto size-10 text-accent" />
        <h1 tabIndex={-1} className="mt-4 text-2xl font-semibold text-ink outline-none">
          {t.heading}
        </h1>
        <p className="mt-2 text-soft">{t.body}</p>
        <ButtonLink to="/" className="mt-6">
          <ArrowLeft aria-hidden="true" className="size-4" />
          {t.back}
        </ButtonLink>
      </div>
    </>
  )
}
