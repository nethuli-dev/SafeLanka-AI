import { cn } from '../../lib/cn'
import { photoFiles, PHOTOS, type PhotoName } from '../../lib/photos'

interface PhotoProps {
  name: PhotoName
  alt: string
  /** How wide the photo is shown, so the browser can pick the smallest file that is sharp enough. */
  sizes: string
  /** For a photo at the top of the page: load it at once. Others wait until they are nearly on screen. */
  priority?: boolean
  className?: string
}

const srcSet = (name: PhotoName, format: 'avif' | 'webp') =>
  photoFiles(name, format)
    .map(({ url, width }) => `${url} ${width}w`)
    .join(', ')

/** A stored photograph: AVIF where the browser supports it, otherwise WebP. */
export function Photo({ name, alt, sizes, priority = false, className }: PhotoProps) {
  const { width, height } = PHOTOS[name]
  return (
    <picture className="contents">
      <source type="image/avif" srcSet={srcSet(name, 'avif')} sizes={sizes} />
      <img
        // loading and sizes come before src: some browsers start the download when src is set.
        loading={priority ? 'eager' : 'lazy'}
        fetchPriority={priority ? 'high' : 'auto'}
        // Decoded with the page when it is the first thing seen, so it never appears as an empty box.
        decoding={priority ? 'sync' : 'async'}
        width={width}
        height={height}
        sizes={sizes}
        srcSet={srcSet(name, 'webp')}
        src={photoFiles(name, 'webp').at(-1)?.url}
        alt={alt}
        className={cn('photo object-cover', className)}
      />
    </picture>
  )
}
