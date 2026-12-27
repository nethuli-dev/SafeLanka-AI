import { BookOpen, FileUp, House, Info, LibraryBig, MessageSquareText, type LucideIcon } from 'lucide-react'

import type { Messages } from '../../i18n/messages'
import { isDocumentUploadEnabled } from '../../lib/features'

export interface NavItem {
  to: string
  /** Key of the link text in the `layout.nav` dictionary section. */
  labelKey: keyof Messages['layout']['nav']
  icon: LucideIcon
}

/**
 * Main navigation: only pages that exist. Documents (upload) appears only when
 * VITE_ENABLE_DOCUMENT_UPLOAD is "true".
 */
export function navItems(): NavItem[] {
  return [
    { to: '/', labelKey: 'home', icon: House },
    { to: '/ask', labelKey: 'ask', icon: MessageSquareText },
    { to: '/search', labelKey: 'search', icon: LibraryBig },
    ...(isDocumentUploadEnabled() ? [{ to: '/documents', labelKey: 'documents' as const, icon: FileUp }] : []),
    { to: '/guide', labelKey: 'guide', icon: BookOpen },
    { to: '/about', labelKey: 'about', icon: Info },
  ]
}
