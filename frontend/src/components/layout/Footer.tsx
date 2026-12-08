import { ApiStatus } from './ApiStatus'

export function Footer() {
  return (
    <footer className="border-t border-slate-200 bg-white">
      <div className="mx-auto max-w-6xl space-y-2 px-4 py-6 text-sm text-slate-600 sm:px-6">
        <p>
          <strong className="font-semibold text-slate-800">
            SafeLanka AI supports preparedness; it does not replace official emergency alerts.
          </strong>{' '}
          In an emergency, follow instructions from the Disaster Management Centre and your local
          authorities.
        </p>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p>
            Answers are AI-generated using available knowledge-base information. The knowledge base is intended to contain
            trusted disaster-preparedness resources.
          </p>
          <ApiStatus />
        </div>
      </div>
    </footer>
  )
}
