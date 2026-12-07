import { FileUp, MessageSquareText, Search, type LucideIcon } from 'lucide-react'

import { isDocumentUploadEnabled } from '../../lib/features'

export interface NavItem {
  to: string
  label: string
  icon: LucideIcon
}

/**
 * Main navigation: only pages that exist. Documents (upload) appears only when
 * VITE_ENABLE_DOCUMENT_UPLOAD is "true"; later milestones add preparedness
 * information here.
 */
export function navItems(): NavItem[] {
  return [
    { to: '/', label: 'Ask', icon: MessageSquareText },
    { to: '/search', label: 'Search', icon: Search },
    ...(isDocumentUploadEnabled() ? [{ to: '/documents', label: 'Documents', icon: FileUp }] : []),
  ]
}
