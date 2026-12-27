import type { ReactNode } from 'react'

import { Notice } from '../components/ui/Notice'
import { PageHeader } from '../components/ui/PageHeader'
import { TranslationNotice } from '../components/ui/TranslationNotice'
import { useI18n } from '../i18n/useI18n'

function Section({ id, title, children }: { id: string; title: string; children: ReactNode }) {
  return (
    <section aria-labelledby={id} className="grid gap-x-10 gap-y-2 py-7 lg:grid-cols-[13rem_minmax(0,1fr)]">
      <h2 id={id} className="text-lg font-semibold text-ink">
        {title}
      </h2>
      <div className="max-w-prose space-y-3 text-ink">{children}</div>
    </section>
  )
}

/** Names of the technologies used; product names are the same in every language. */
const TECHNOLOGIES = {
  frontend: 'React, TypeScript, Vite, Tailwind CSS',
  backend: 'Python, FastAPI',
  search: 'Qdrant, multilingual-e5-small',
  ai: 'Google Gemini',
} as const

/** About the Project: what it does, how it works and what it cannot do. */
export function AboutPage() {
  const { messages } = useI18n()
  const t = messages.about

  return (
    <>
      <title>{messages.common.pageTitle(t.pageTitle)}</title>

      <PageHeader title={t.heading} description={t.description} />

      <TranslationNotice className="mb-6" />

      <div className="divide-y divide-line border-y border-line">
        <Section id="about-why" title={t.whyHeading}>
          <p>{t.why1}</p>
          <p>{t.why2}</p>
        </Section>

        <Section id="about-how" title={t.howHeading}>
          <p>{t.howIntro}</p>
          <ol className="list-decimal space-y-2 pl-6 marker:font-semibold marker:text-accent">
            {[t.how1, t.how2, t.how3, t.how4].map((step) => (
              <li key={step} className="pl-1">
                {step}
              </li>
            ))}
          </ol>
        </Section>

        <Section id="about-citations" title={t.citationsHeading}>
          <p>{t.citations1}</p>
          <p>{t.citations2}</p>
        </Section>

        <Section id="about-languages" title={t.languagesHeading}>
          <p>{t.languages1}</p>
          <p>{t.languages2}</p>
        </Section>

        <Section id="about-technology" title={t.technologyHeading}>
          <dl className="grid gap-x-6 gap-y-1 sm:grid-cols-[auto_minmax(0,1fr)] sm:gap-y-2">
            {(Object.keys(TECHNOLOGIES) as (keyof typeof TECHNOLOGIES)[]).map((key) => (
              <div key={key} className="contents">
                <dt className="text-soft">{t.technology[key]}</dt>
                <dd lang="en" className="mb-2 font-medium sm:mb-0">
                  {TECHNOLOGIES[key]}
                </dd>
              </div>
            ))}
          </dl>
        </Section>

        <Section id="about-limits" title={t.limitsHeading}>
          <ul className="list-disc space-y-2 pl-6 marker:text-accent">
            {[t.limit1, t.limit2, t.limit3, t.limit4, t.limit5].map((limit) => (
              <li key={limit} className="pl-1">
                {limit}
              </li>
            ))}
          </ul>
        </Section>
      </div>

      <Notice tone="emergency" title={messages.emergency.title} announce={false} className="mt-8">
        {messages.emergency.body}
      </Notice>
    </>
  )
}
