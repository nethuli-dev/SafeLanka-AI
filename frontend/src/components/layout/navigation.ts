import { FileUp, MessageSquareText, Search, type LucideIcon } from 'lucide-react'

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
 * VITE_ENABLE_DOCUMENT_UPLOAD is "true"; later milestones add preparedness
 * information here.
 */
export function navItems(): NavItem[] {
  return [
    { to: '/', labelKey: 'ask', icon: MessageSquareText },
    { to: '/search', labelKey: 'search', icon: Search },
    ...(isDocumentUploadEnabled() ? [{ to: '/documents', labelKey: 'documents' as const, icon: FileUp }] : []),
  ]
}
