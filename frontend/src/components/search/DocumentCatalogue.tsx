import { Link } from 'react-router'

import { useI18n } from '../../i18n/useI18n'
import { CATALOGUE } from '../../lib/documentCatalogue'
import { ExternalLink } from '../ui/ExternalLink'

/**
 * The documents prepared for the demonstration, with their real publishers.
 * The backend cannot list its documents, so the intro says that this is not a
 * list of what is loaded.
 */
export function DocumentCatalogue({ uploadEnabled }: { uploadEnabled: boolean }) {
  const { messages } = useI18n()
  const t = messages.library

  return (
    <section aria-labelledby="catalogue-heading" className="mt-10 border-t border-line pt-8">
      <h2 id="catalogue-heading" className="text-lg font-semibold text-ink">
        {t.heading}
      </h2>
      <p className="mt-1 max-w-prose text-sm text-soft">{t.intro}</p>
      {uploadEnabled && (
        <p className="mt-2 text-sm">
          <Link to="/documents" className="font-semibold text-accent underline underline-offset-4 hover:text-accent-strong">
            {t.addDocument}
          </Link>
        </p>
      )}

      <ul role="list" className="mt-4 divide-y divide-line rounded-card border border-line bg-surface">
        {CATALOGUE.map((document) => (
          <li key={document.id} className="flex flex-col gap-3 p-4 sm:flex-row sm:items-start sm:justify-between sm:gap-6 sm:p-5">
            <div className="min-w-0">
              <h3 lang="en" className="font-semibold text-ink">
                {document.title}
              </h3>
              <p lang="en" className="mt-0.5 text-sm text-soft">
                {document.publisher}
              </p>
              <dl className="mt-3 grid grid-cols-[auto_minmax(0,1fr)] gap-x-4 gap-y-1 text-sm">
                <dt className="text-soft">{t.topic}</dt>
                <dd className="text-ink">{messages.topics[document.topic].title}</dd>
                <dt className="text-soft">{t.origin}</dt>
                <dd className="text-ink">{messages.sources.origin[document.origin]}</dd>
                <dt className="text-soft">{t.year}</dt>
                <dd className="text-ink">{document.year}</dd>
                <dt className="text-soft">{t.length}</dt>
                <dd className="text-ink">{t.pages(document.pages)}</dd>
                <dt className="text-soft">{t.language}</dt>
                <dd className="text-ink">{t.english}</dd>
              </dl>
            </div>
            <ExternalLink href={document.url} text={t.openOriginal} about={document.title} className="shrink-0" />
          </li>
        ))}
      </ul>
    </section>
  )
}
