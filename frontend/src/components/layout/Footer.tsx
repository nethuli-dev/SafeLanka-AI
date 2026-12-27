import { useI18n } from '../../i18n/useI18n'

export function Footer() {
  const { messages } = useI18n()
  const t = messages.footer
  return (
    <footer className="border-t border-line px-4 py-6 text-sm text-soft sm:px-6 lg:px-8">
      <div className="mx-auto max-w-5xl space-y-2">
        <p>
          <strong className="font-semibold text-ink">{t.notReplacement}</strong> {t.followOfficial}
        </p>
        <p>{t.aiGenerated}</p>
        <p>{messages.layout.tagline}</p>
      </div>
    </footer>
  )
}
