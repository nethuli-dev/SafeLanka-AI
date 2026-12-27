import { ExternalLink as ExternalLinkIcon } from 'lucide-react'

import { useI18n } from '../../i18n/useI18n'
import { cn } from '../../lib/cn'
import { safeExternalUrl } from '../../lib/urls'

/** A link to another website, in a new tab. Shows nothing unless the address is a safe https one. */
export function ExternalLink({ href, text, about, className }: { href: string; text: string; about: string; className?: string }) {
  const { newTab } = useI18n().messages.common
  const url = safeExternalUrl(href)
  if (!url) return null
  return (
    <a
      href={url}
      target="_blank"
      rel="noopener noreferrer"
      aria-label={`${text}: ${about} (${newTab})`}
      className={cn(
        'inline-flex min-h-6 items-center gap-1.5 text-sm font-semibold text-accent underline decoration-accent-line underline-offset-4 hover:text-accent-strong hover:decoration-accent',
        className,
      )}
    >
      {text}
      <ExternalLinkIcon aria-hidden="true" className="size-4 shrink-0" />
    </a>
  )
}
