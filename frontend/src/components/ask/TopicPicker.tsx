import { useId } from 'react'
import { useI18n } from '../../i18n/useI18n'
import { TOPICS, type TopicKey } from '../../lib/topics'
import { Card } from '../ui/Card'

interface TopicPickerProps {
  /** Called with the topic, not its text, so the example can follow a language change. */
  onPick: (topic: TopicKey) => void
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
      <h2 id={`${id}-heading`} className="text-base font-semibold text-ink">
        {t.heading}
      </h2>
      <p className="mt-1 text-sm text-soft">{t.intro}</p>

      <ul role="list" className="mt-4 grid gap-2 sm:grid-cols-2 xl:grid-cols-1">
        {TOPICS.map(({ key, icon: Icon }) => (
          <li key={key}>
            {/* aria-disabled, not disabled: the buttons stay in the tab order while a request runs. */}
            <button
              type="button"
              aria-labelledby={`${id}-${key}-title`}
              aria-describedby={`${id}-${key}-question`}
              aria-disabled={busy}
              onClick={() => {
                if (!busy) onPick(key)
              }}
              className="flex h-full w-full items-start gap-3 rounded-lg border border-line bg-surface p-3 text-left transition-colors not-aria-disabled:hover:border-accent not-aria-disabled:hover:bg-accent-soft aria-disabled:cursor-not-allowed aria-disabled:opacity-60"
            >
              <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-accent-soft text-accent-ink">
                <Icon aria-hidden="true" className="size-5" />
              </span>
              <span className="min-w-0">
                <span id={`${id}-${key}-title`} className="block text-sm font-semibold text-ink">
                  {t[key].title}
                </span>
                <span id={`${id}-${key}-question`} className="mt-0.5 block text-sm text-soft">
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
