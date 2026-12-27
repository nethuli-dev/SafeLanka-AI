import { MessageSquareText } from 'lucide-react'

import { ButtonLink } from '../components/ui/Button'
import { ExternalLink } from '../components/ui/ExternalLink'
import { Notice } from '../components/ui/Notice'
import { PageHeader } from '../components/ui/PageHeader'
import { TranslationNotice } from '../components/ui/TranslationNotice'
import type { Messages } from '../i18n/messages'
import { useI18n } from '../i18n/useI18n'
import { catalogueDocument, GUIDE, type CatalogueDocument } from '../lib/documentCatalogue'
import { TOPICS, type AskLinkState, type OfferedTopic } from '../lib/topics'

/** The lines of one topic, with their text in the selected language. */
function guideLines(topic: OfferedTopic, messages: Messages) {
  const texts: Record<string, string> = messages.guide.topics[topic]
  return GUIDE[topic].map(({ key, document, from, to }) => ({
    text: texts[key],
    document: catalogueDocument(document),
    pages: messages.guide.pages(from, to ?? from),
  }))
}

function GuideSource({ document }: { document: CatalogueDocument }) {
  const { messages } = useI18n()
  return (
    <div className="text-sm">
      <p lang="en" className="font-medium text-ink">
        {document.title}
      </p>
      <p lang="en" className="text-soft">
        {document.publisher}, {document.year}
      </p>
      <p className="mt-1 text-soft">{messages.sources.origin[document.origin]}</p>
      <ExternalLink href={document.url} text={messages.library.openOriginal} about={document.title} className="mt-1" />
    </div>
  )
}

/**
 * Preparedness Guide: for each topic, what the demonstration documents cover,
 * on which pages, and who published them. It gives no advice of its own, so it
 * cannot turn a foreign procedure into Sri Lankan guidance.
 */
export function GuidePage() {
  const { messages } = useI18n()
  const t = messages.guide

  return (
    <>
      <title>{messages.common.pageTitle(t.pageTitle)}</title>

      <PageHeader title={t.heading} description={t.description} />

      <div className="space-y-4">
        <Notice tone="warning" title={t.limitsTitle} announce={false}>
          {t.limitsBody}
        </Notice>
        <TranslationNotice />
      </div>

      <nav aria-label={t.topicsNavigation} className="mt-6">
        <ul role="list" className="flex flex-wrap gap-2">
          {TOPICS.map(({ key }) => (
            <li key={key}>
              <a
                href={`#guide-${key}`}
                className="inline-flex min-h-10 items-center rounded-lg border border-field bg-surface px-3 text-sm font-medium text-ink transition-colors hover:border-accent hover:text-accent"
              >
                {messages.topics[key].title}
              </a>
            </li>
          ))}
        </ul>
      </nav>

      <div className="mt-8 divide-y divide-line border-t border-line">
        {TOPICS.map(({ key, icon: Icon }) => {
          const lines = guideLines(key, messages)
          const documents = [...new Set(lines.map((line) => line.document))]
          return (
            <section key={key} id={`guide-${key}`} aria-labelledby={`guide-${key}-heading`} className="scroll-mt-20 py-8">
              <h2
                id={`guide-${key}-heading`}
                tabIndex={-1}
                className="flex items-center gap-3 text-xl font-semibold text-ink outline-none"
              >
                <Icon aria-hidden="true" className="size-6 shrink-0 text-accent" />
                {messages.topics[key].title}
              </h2>
              {key === 'general' && <p className="mt-2 max-w-prose text-sm text-soft">{t.generalNote}</p>}

              <div className="mt-4 grid grid-cols-[minmax(0,1fr)] gap-6 xl:grid-cols-[minmax(0,1fr)_18rem] xl:gap-10">
                <div>
                  <h3 className="text-sm font-semibold text-ink">{t.coversHeading}</h3>
                  <ul role="list" className="mt-2 space-y-3">
                    {lines.map((line) => (
                      <li key={line.text}>
                        <p className="text-ink">{line.text}</p>
                        <p className="text-sm text-soft">
                          {line.pages}
                          {documents.length > 1 && (
                            <>
                              , <span lang="en">{line.document.title}</span>
                            </>
                          )}
                        </p>
                      </li>
                    ))}
                  </ul>
                  <ButtonLink
                    to="/ask"
                    state={{ topic: key } satisfies AskLinkState}
                    variant="secondary"
                    aria-label={`${t.askAbout}: ${messages.topics[key].question}`}
                    className="mt-5"
                  >
                    <MessageSquareText aria-hidden="true" className="size-4 text-accent" />
                    {t.askAbout}
                  </ButtonLink>
                </div>
                <div>
                  <h3 className="text-sm font-semibold text-ink">{messages.sources.heading}</h3>
                  <div className="mt-2 space-y-5">
                    {documents.map((document) => (
                      <GuideSource key={document.id} document={document} />
                    ))}
                  </div>
                </div>
              </div>
            </section>
          )
        })}
      </div>
    </>
  )
}
