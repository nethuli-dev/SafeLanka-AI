import { MessageSquareText, type LucideIcon } from 'lucide-react'

export interface NavItem {
  to: string
  label: string
  icon: LucideIcon
}

/**
 * Main navigation. Only implemented pages are listed; later milestones add
 * Search, Documents and preparedness information here.
 */
export const NAV_ITEMS: NavItem[] = [{ to: '/', label: 'Ask', icon: MessageSquareText }]
