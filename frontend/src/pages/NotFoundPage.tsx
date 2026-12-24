import { Link } from 'react-router'
import { ArrowLeft, Compass } from 'lucide-react'

import { useI18n } from '../i18n/useI18n'

export function NotFoundPage() {
  const { messages } = useI18n()
  const t = messages.notFound
  return (
    <>
      <title>{messages.common.pageTitle(t.pageTitle)}</title>
      <div className="mx-auto max-w-lg py-12 text-center">
        <Compass aria-hidden="true" className="mx-auto size-10 text-brand-700" />
        <h1 tabIndex={-1} className="mt-4 text-2xl font-bold text-slate-900">
          {t.heading}
        </h1>
        <p className="mt-2 text-slate-600">{t.body}</p>
        <Link
          to="/"
          className="mt-6 inline-flex items-center gap-2 rounded-lg bg-brand-700 px-4 py-2.5 text-sm font-semibold text-white hover:bg-brand-800"
        >
          <ArrowLeft aria-hidden="true" className="size-4" />
          {t.back}
        </Link>
      </div>
    </>
  )
}
