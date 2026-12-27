/**
 * The homepage photographs. All are stored with the app, so no other website
 * is contacted to show them. Sources and licences: docs/image-credits.md,
 * and "Photo credits" at the end of the homepage.
 */
export type PhotoName = 'hero' | 'floods' | 'landslides' | 'lightning' | 'tsunami' | 'kit' | 'plan'

interface PhotoRecord {
  /** File name prefix in assets/photos: `<file>-<width>.avif` and `.webp`. */
  file: string
  /** Size of the largest file, so the browser can reserve the space. */
  width: number
  height: number
  /** Credit, in English as published: names are not translated. */
  title: string
  author: string
  licence: string
  /** Null for public-domain work without a licence page. */
  licenceUrl: string | null
  page: string
}

const COMMONS = 'https://commons.wikimedia.org/wiki/File:'
const CC_BY_2 = { licence: 'CC BY 2.0', licenceUrl: 'https://creativecommons.org/licenses/by/2.0/' }
const CC_BY_4 = { licence: 'CC BY 4.0', licenceUrl: 'https://creativecommons.org/licenses/by/4.0/' }

export const PHOTOS: Record<PhotoName, PhotoRecord> = {
  hero: {
    file: 'hero', width: 1920, height: 1127,
    title: 'Ella Gap (Valley), dramatic clouds over mountains of Sri Lanka', author: 'Vyacheslav Argenberg', ...CC_BY_4,
    page: `${COMMONS}Ella_Gap_(Valley),_dramatic_clouds_over_mountains_of_Sri_Lanka.jpg`,
  },
  floods: {
    file: 'flood', width: 960, height: 640,
    title: 'Sri Lanka - 043 - Weathering the monsoon', author: 'McKay Savage', ...CC_BY_2,
    page: `${COMMONS}Sri_Lanka_-_043_-_Weathering_the_monsoon_(1632251492).jpg`,
  },
  landslides: {
    file: 'landslide', width: 960, height: 640,
    title: 'Ella Valley, Sri Lanka, Slopes', author: 'Vyacheslav Argenberg', ...CC_BY_4,
    page: `${COMMONS}Ella_Valley,_Sri_Lanka,_Slopes.jpg`,
  },
  lightning: {
    file: 'lightning', width: 960, height: 640,
    title: 'Lightning bolt, Johnston, Iowa', author: 'Kevin Skow, NOAA National Weather Service',
    licence: 'Public domain', licenceUrl: null,
    page: `${COMMONS}Lightning_bolt,_Johnston,_Iowa_(27661834650).jpg`,
  },
  tsunami: {
    file: 'tsunami', width: 960, height: 640,
    title: 'Mirissa Sri Lanka', author: 'dronepicr', ...CC_BY_2,
    page: `${COMMONS}Mirissa_Sri_Lanka_(29446442583).jpg`,
  },
  kit: {
    file: 'kit', width: 960, height: 640,
    title: 'First Aid Kit for Immediate Emergency Response 01', author: 'ABORISADEADETONA',
    licence: 'CC0 1.0', licenceUrl: 'https://creativecommons.org/publicdomain/zero/1.0/',
    page: `${COMMONS}First_Aid_Kit_for_Immediate_Emergency_Response_01.jpg`,
  },
  plan: {
    file: 'plan', width: 960, height: 640,
    title: 'Person writing in a notebook while sitting at a desk', author: 'Shixart1985', ...CC_BY_2,
    page: `${COMMONS}Person_writing_in_a_notebook_while_sitting_at_a_desk.jpg`,
  },
}

const FILES = import.meta.glob<string>('../assets/photos/*.{avif,webp}', { eager: true, query: '?url', import: 'default' })

/** A photo's files in one format, smallest first, with their widths. */
export function photoFiles(name: PhotoName, format: 'avif' | 'webp'): { url: string; width: number }[] {
  const pattern = new RegExp(`/${PHOTOS[name].file}-(\\d+)\\.${format}$`)
  return Object.entries(FILES)
    .flatMap(([path, url]) => {
      const match = pattern.exec(path)
      return match ? [{ url, width: Number(match[1]) }] : []
    })
    .sort((a, b) => a.width - b.width)
}
