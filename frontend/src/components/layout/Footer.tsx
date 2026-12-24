import { useI18n } from '../../i18n/useI18n'
import { Logo } from '../brand/Logo'
import { ApiStatus } from './ApiStatus'

export function Footer() {
  const { messages } = useI18n()
  const t = messages.footer
  return (
    <footer className="on-dark mt-6 bg-navy-950 text-slate-300">
      <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
        <div className="flex flex-col gap-6 md:flex-row md:justify-between md:gap-10">
          <div className="max-w-xs space-y-2">
            <Logo inverse />
            <p className="text-sm text-slate-400">{messages.layout.tagline}</p>
          </div>
          <div className="max-w-2xl space-y-2 text-sm">
            <p>
              <strong className="font-semibold text-white">{t.notReplacement}</strong> {t.followOfficial}
            </p>
            <p className="text-slate-400">{t.aiGenerated}</p>
          </div>
        </div>
        <div className="mt-6 border-t border-white/10 pt-4">
          <ApiStatus />
        </div>
      </div>
    </footer>
  )
}
