import { Backpack, CloudLightning, Droplets, Mountain, Waves, type LucideIcon } from 'lucide-react'

import type { Messages } from '../i18n/messages'

export type TopicKey = Exclude<keyof Messages['topics'], 'heading' | 'intro'>

/**
 * The topics offered in the app: only those the demonstration documents cover
 * (see the root README). The translated `heat` text is kept, but not offered
 * until a suitable document exists.
 */
export const TOPICS = [
  { key: 'floods', icon: Droplets },
  { key: 'landslides', icon: Mountain },
  { key: 'lightning', icon: CloudLightning },
  { key: 'tsunami', icon: Waves },
  { key: 'general', icon: Backpack },
] as const satisfies readonly { key: TopicKey; icon: LucideIcon }[]

export type OfferedTopic = (typeof TOPICS)[number]['key']

/** Router state that opens the Ask page with a topic's example question in the box (nothing is sent). */
export interface AskLinkState {
  topic: OfferedTopic
}

/** The topic in a location's state, if it is one the app offers. History state is not trusted. */
export function topicFromState(state: unknown): OfferedTopic | null {
  const topic = (state as Partial<AskLinkState> | null)?.topic
  return TOPICS.find(({ key }) => key === topic)?.key ?? null
}
