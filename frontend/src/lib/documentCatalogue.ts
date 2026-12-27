import type { SourceOrigin } from '../api/types'
import type { Messages } from '../i18n/messages'
import type { OfferedTopic } from './topics'

/**
 * The four documents prepared for the local demonstration (root README, "Load
 * the demonstration documents"; details in backend/eval/public/sources.json).
 *
 * Fixed reference data. The backend has no endpoint that lists documents, so
 * the app cannot know which of these are loaded, and the pages say so. Titles
 * and publishers stay in English, as printed on the documents.
 */
export interface CatalogueDocument {
  id: 'nbroLandslide' | 'femaFlood' | 'femaThunderstorm' | 'femaTsunami'
  title: string
  publisher: string
  origin: SourceOrigin
  year: number
  pages: number
  topic: OfferedTopic
  /** The publisher's own copy. */
  url: string
}

const FEMA = 'Federal Emergency Management Agency (FEMA) / Ready.gov'

export const CATALOGUE: readonly CatalogueDocument[] = [
  {
    id: 'nbroLandslide',
    title: 'Are you prepared to face monsoon induced landslides?',
    publisher: 'National Building Research Organisation (NBRO)',
    origin: 'sri_lanka',
    year: 2021,
    pages: 7,
    topic: 'landslides',
    url: 'https://www.nbro.gov.lk/images/webnews/ArticleMonsoonPreparednessEnglish.pdf',
  },
  {
    id: 'femaFlood',
    title: 'Be Prepared for a Flood',
    publisher: FEMA,
    origin: 'international',
    year: 2024,
    pages: 2,
    topic: 'floods',
    url: 'https://www.ready.gov/sites/default/files/2024-11/fema_flood-hazard-info-sheet.pdf',
  },
  {
    id: 'femaThunderstorm',
    title: 'Be Prepared for a Thunderstorm, Lightning or Hail',
    publisher: FEMA,
    origin: 'international',
    year: 2018,
    pages: 2,
    topic: 'lightning',
    url: 'https://www.ready.gov/sites/default/files/2024-08/ready-gov_thunderstorm_info-sheet.pdf',
  },
  {
    id: 'femaTsunami',
    title: 'Be Prepared for a Tsunami',
    publisher: FEMA,
    origin: 'international',
    year: 2018,
    pages: 2,
    topic: 'tsunami',
    url: 'https://www.ready.gov/sites/default/files/2024-08/ready-gov_tsunami_info-sheet.pdf',
  },
]

type GuideTopics = Messages['guide']['topics']

/** One line of the guide: what a document covers, and on which pages. `key` names its text. */
export interface GuideEntry<T extends OfferedTopic = OfferedTopic> {
  key: keyof GuideTopics[T]
  document: CatalogueDocument['id']
  from: number
  to?: number
}

/**
 * Where each topic is covered, checked against the PDFs page by page. This is
 * a table of contents, not advice: the guidance itself stays in the documents.
 */
export const GUIDE: { [T in OfferedTopic]: readonly GuideEntry<T>[] } = {
  floods: [
    { key: 'overview', document: 'femaFlood', from: 1 },
    { key: 'before', document: 'femaFlood', from: 2 },
    { key: 'during', document: 'femaFlood', from: 2 },
    { key: 'after', document: 'femaFlood', from: 2 },
  ],
  landslides: [
    { key: 'areas', document: 'nbroLandslide', from: 1 },
    { key: 'warnings', document: 'nbroLandslide', from: 2, to: 3 },
    { key: 'signs', document: 'nbroLandslide', from: 4 },
    { key: 'before', document: 'nbroLandslide', from: 5, to: 6 },
    { key: 'during', document: 'nbroLandslide', from: 6, to: 7 },
    { key: 'danger', document: 'nbroLandslide', from: 7 },
  ],
  lightning: [
    { key: 'overview', document: 'femaThunderstorm', from: 1 },
    { key: 'before', document: 'femaThunderstorm', from: 2 },
    { key: 'during', document: 'femaThunderstorm', from: 2 },
    { key: 'after', document: 'femaThunderstorm', from: 2 },
  ],
  tsunami: [
    { key: 'overview', document: 'femaTsunami', from: 1 },
    { key: 'before', document: 'femaTsunami', from: 2 },
    { key: 'during', document: 'femaTsunami', from: 2 },
    { key: 'after', document: 'femaTsunami', from: 2 },
  ],
  general: [
    { key: 'supplies', document: 'femaFlood', from: 2 },
    { key: 'contact', document: 'femaTsunami', from: 2 },
  ],
}

export function catalogueDocument(id: CatalogueDocument['id']): CatalogueDocument {
  // Every id is in the list: the type allows no other.
  return CATALOGUE.find((document) => document.id === id)!
}
