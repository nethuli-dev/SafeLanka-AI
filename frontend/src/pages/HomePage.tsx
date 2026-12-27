import { BookOpenText, LibraryBig, MessageSquareText } from 'lucide-react'
import { Link } from 'react-router'

import { ButtonLink } from '../components/ui/Button'
import { ExternalLink } from '../components/ui/ExternalLink'
import { Notice } from '../components/ui/Notice'
import { Photo } from '../components/ui/Photo'
import { TranslationNotice } from '../components/ui/TranslationNotice'
import { useI18n } from '../i18n/useI18n'
import { cn } from '../lib/cn'
import { PHOTOS } from '../lib/photos'
import type { AskLinkState } from '../lib/topics'

const textLink =
  'inline-flex min-h-6 items-center font-semibold text-accent underline decoration-accent-line underline-offset-4 hover:text-accent-strong hover:decoration-accent'

const HAZARDS = ['floods', 'landslides', 'lightning', 'tsunami'] as const

const RESOURCES = [
  { key: 'guide', to: '/guide', icon: BookOpenText },
  { key: 'library', to: '/search', icon: LibraryBig },
] as const

/** A photo card is at most half the content width, or full width on a phone. */
const CARD_SIZES = '(min-width: 96rem) 18rem, (min-width: 64rem) 30rem, (min-width: 40rem) 50vw, 100vw'

const photoCard =
  'group relative flex flex-col overflow-hidden rounded-card border border-line bg-surface shadow-raised transition-colors hover:border-accent has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-accent'
const cardPhoto = 'w-full transition-transform duration-300 motion-safe:group-hover:scale-[1.03]'
/** One link per card; its click area covers the whole card. */
const cardLink = 'outline-none after:absolute after:inset-0 group-hover:text-accent group-hover:underline group-hover:underline-offset-4'

/** Who took the photographs, and under which licence: most require it wherever they are shown. */
function PhotoCredits() {
  const { messages } = useI18n()
  const t = messages.home
  return (
    <details className="mt-8 border-t border-line pt-4 text-sm text-soft">
      <summary className="w-fit cursor-pointer py-1 font-semibold text-ink">{t.photoCredits}</summary>
      <p className="mt-2 max-w-prose">{t.photoNote}</p>
      <ul role="list" className="mt-3 space-y-2">
        {Object.values(PHOTOS).map(({ title, author, licence, licenceUrl, page }) => (
          <li key={page} lang="en" className="flex flex-wrap items-center gap-x-3">
            <ExternalLink href={page} text={title} about={author} />
            <span>{author}</span>
            {licenceUrl ? <ExternalLink href={licenceUrl} text={licence} about={title} /> : <span>{licence}</span>}
          </li>
        ))}
      </ul>
    </details>
  )
}

/** Home: what the assistant is for, and the shortest ways into it. */
export function HomePage() {
  const { messages } = useI18n()
  const t = messages.home

  return (
    <>
      <title>{messages.common.pageTitle(t.pageTitle)}</title>

      {/* Photo above the text on small screens; behind it, on the right, on larger ones. */}
      <div className="relative isolate overflow-hidden rounded-2xl bg-photo-shade">
        <Photo
          name="hero"
          alt={t.photos.hero}
          sizes="(min-width: 80rem) 50rem, 100vw"
          priority
          className="h-52 w-full object-[50%_60%] sm:h-64 xl:absolute xl:inset-y-0 xl:right-0 xl:-z-20 xl:h-full xl:w-[68%] xl:object-[50%_70%]"
        />
        {/* Solid behind the text, clear over the ridge. */}
        <div aria-hidden="true" className="absolute inset-y-0 right-0 -z-10 hidden w-[68.5%] bg-linear-to-r from-photo-shade via-photo-shade/75 via-25% to-transparent to-60% xl:block" />
        <div className="on-photo on-dark px-5 pt-6 pb-8 text-ink sm:px-8 xl:max-w-[32rem] xl:pr-4 xl:pl-10 xl:py-14">
          <h1 tabIndex={-1} className="text-3xl font-semibold tracking-tight text-balance outline-none sm:text-4xl xl:text-5xl">
            {t.heading}
          </h1>
          <p className="mt-4 max-w-prose text-lg text-soft">{t.description}</p>
          <div className="mt-6 flex flex-wrap gap-3">
            <ButtonLink to="/ask" className="min-h-12 px-5 text-base">
              <MessageSquareText aria-hidden="true" className="size-5" />
              {t.askButton}
            </ButtonLink>
            <ButtonLink to="/search" variant="secondary" className="min-h-12 px-5 text-base">
              {t.libraryButton}
            </ButtonLink>
          </div>
          <p className="mt-6 max-w-prose text-sm text-soft">{t.sourcesNote}</p>
        </div>
      </div>

      <section aria-labelledby="home-topics-heading" className="mt-10">
        <h2 id="home-topics-heading" className="text-xl font-semibold text-ink">
          {t.topicsHeading}
        </h2>
        <p className="mt-1 text-soft">{t.topicsIntro}</p>
        <ul role="list" className="mt-5 grid gap-5 sm:grid-cols-2 2xl:grid-cols-4">
          {HAZARDS.map((key) => (
            <li key={key} className={photoCard}>
              <div className="overflow-hidden">
                <Photo name={key} alt={t.photos[key]} sizes={CARD_SIZES} className={cn(cardPhoto, 'aspect-video')} />
              </div>
              <div className="flex flex-1 flex-col p-5">
                <h3 className="text-lg font-semibold text-ink">
                  <Link
                    to="/ask"
                    state={{ topic: key } satisfies AskLinkState}
                    aria-label={`${t.cards[key].title}: ${messages.topics[key].question}`}
                    className={cardLink}
                  >
                    {t.cards[key].title}
                  </Link>
                </h3>
                <p className="mt-1 text-sm text-soft">{t.cards[key].text}</p>
                {/* The question the card opens; already part of the link's name. */}
                <p aria-hidden="true" className="mt-auto flex items-start gap-2 pt-4 text-sm font-medium text-accent">
                  <MessageSquareText className="mt-0.5 size-4 shrink-0" />
                  <span>{messages.topics[key].question}</span>
                </p>
              </div>
            </li>
          ))}
        </ul>
      </section>

      <div className="mt-8 space-y-4">
        <Notice tone="emergency" title={messages.emergency.title} announce={false}>
          {messages.emergency.body}
        </Notice>
        <TranslationNotice />
      </div>

      <section aria-labelledby="home-prepare-heading" className="mt-12">
        <h2 id="home-prepare-heading" className="text-xl font-semibold text-ink">
          {t.prepareHeading}
        </h2>
        <p className="mt-1 text-soft">{t.prepareIntro}</p>
        <div className="mt-5 grid grid-cols-[minmax(0,1fr)] gap-5 xl:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
          <ul role="list" className="grid gap-5 sm:grid-cols-2">
            <li className={photoCard}>
              <div className="overflow-hidden">
                <Photo name="kit" alt={t.photos.kit} sizes={CARD_SIZES} className={cn(cardPhoto, 'aspect-3/2')} />
              </div>
              <div className="p-5">
                <h3 className="text-lg font-semibold text-ink">
                  <Link to="/ask" state={{ topic: 'general' } satisfies AskLinkState} className={cardLink}>
                    {t.prepare.kit.title}
                  </Link>
                </h3>
                <p className="mt-1 text-sm text-soft">{t.prepare.kit.text}</p>
              </div>
            </li>
            <li className={photoCard}>
              <div className="overflow-hidden">
                <Photo name="plan" alt={t.photos.plan} sizes={CARD_SIZES} className={cn(cardPhoto, 'aspect-3/2')} />
              </div>
              <div className="p-5">
                <h3 className="text-lg font-semibold text-ink">
                  <Link to="/guide#guide-general" className={cardLink}>
                    {t.prepare.plan.title}
                  </Link>
                </h3>
                <p className="mt-1 text-sm text-soft">{t.prepare.plan.text}</p>
              </div>
            </li>
          </ul>
          <ul role="list" className="grid content-stretch gap-5 sm:grid-cols-2 xl:grid-cols-1">
            {RESOURCES.map(({ key, to, icon: Icon }) => (
              <li key={key} className="group relative rounded-card border border-line bg-accent-soft p-5 transition-colors hover:border-accent">
                <Icon aria-hidden="true" className="size-6 text-accent" />
                <h3 className="mt-3 text-lg font-semibold text-ink">
                  <Link to={to} className={cardLink}>
                    {t.prepare[key].title}
                  </Link>
                </h3>
                <p className="mt-1 text-sm text-soft">{t.prepare[key].text}</p>
              </li>
            ))}
          </ul>
        </div>
      </section>

      <section aria-labelledby="home-how-heading" className="mt-10 border-t border-line pt-8">
        <h2 id="home-how-heading" className="text-lg font-semibold text-ink">
          {t.howHeading}
        </h2>
        {/* A real sequence, so it is numbered. */}
        <ol className="mt-3 max-w-prose list-decimal space-y-2 pl-6 marker:font-semibold marker:text-accent">
          <li className="pl-1">{t.how1}</li>
          <li className="pl-1">{t.how2}</li>
          <li className="pl-1">{t.how3}</li>
        </ol>
        <p className="mt-4 flex flex-wrap gap-x-6 gap-y-2 text-sm">
          <Link to="/about" className={textLink}>
            {t.aboutLink}
          </Link>
          <Link to="/guide" className={textLink}>
            {t.guideLink}
          </Link>
        </p>
      </section>

      <PhotoCredits />
    </>
  )
}
