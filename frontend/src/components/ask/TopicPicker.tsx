import { useId } from 'react'
import { Backpack, CloudLightning, Compass, Droplets, Mountain, Waves, type LucideIcon } from 'lucide-react'

import type { Messages } from '../../i18n/messages'
import { useI18n } from '../../i18n/useI18n'
import { Card } from '../ui/Card'

type TopicKey = Exclude<keyof Messages['topics'], 'heading' | 'intro'>

// Only topics the demonstration documents cover (see the root README). The
// translated `heat` text is kept, but not shown until a suitable document exists.
const TOPICS: { key: TopicKey; icon: LucideIcon }[] = [
  { key: 'floods', icon: Droplets },
  { key: 'landslides', icon: Mountain },
  { key: 'lightning', icon: CloudLightning },
  { key: 'tsunami', icon: Waves },
  { key: 'general', icon: Backpack },
]

interface TopicPickerProps {
  /** Called with the topic's example question (in the selected language). */
  onPick: (question: string) => void
  /** While a question is being answered, the topics cannot change it. */
  busy: boolean
}

/**
 * Example questions by hazard. Choosing one only fills in the question box;
 * nothing is sent until the user asks. These are fixed examples: nothing here
 * reflects current conditions, and the intro says so.
 */
export function TopicPicker({ onPick, busy }: TopicPickerProps) {
  const { messages } = useI18n()
  const t = messages.topics
  const id = useId()

  return (
    <Card aria-labelledby={`${id}-heading`}>
      <h2 id={`${id}-heading`} className="flex items-center gap-2 text-base font-semibold text-slate-900">
        <Compass aria-hidden="true" className="size-5 text-brand-700" />
        {t.heading}
      </h2>
      <p className="mt-1 text-sm text-slate-600">{t.intro}</p>

      <ul role="list" className="mt-4 grid gap-2 sm:grid-cols-2 lg:grid-cols-1">
        {TOPICS.map(({ key, icon: Icon }) => (
          <li key={key}>
            {/* aria-disabled, not disabled: the buttons stay in the tab order while a request runs. */}
            <button
              type="button"
              aria-labelledby={`${id}-${key}-title`}
              aria-describedby={`${id}-${key}-question`}
              aria-disabled={busy}
              onClick={() => {
                if (!busy) onPick(t[key].question)
              }}
              className="flex h-full w-full items-start gap-3 rounded-xl border border-slate-200 bg-white p-3 text-left transition-colors not-aria-disabled:hover:border-brand-300 not-aria-disabled:hover:bg-brand-50/60 aria-disabled:cursor-not-allowed aria-disabled:opacity-60"
            >
              <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-navy-950 text-cyan-300">
                <Icon aria-hidden="true" className="size-5" />
              </span>
              <span className="min-w-0">
                <span id={`${id}-${key}-title`} className="block text-sm font-semibold text-slate-900">
                  {t[key].title}
                </span>
                <span id={`${id}-${key}-question`} className="mt-0.5 block text-sm text-slate-600">
                  {t[key].question}
                </span>
              </span>
            </button>
          </li>
        ))}
      </ul>
    </Card>
  )
}
