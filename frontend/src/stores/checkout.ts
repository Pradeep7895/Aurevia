import type { RoomSelection } from '@/features/hotels/types'

export interface CheckoutDraft {
  hotel: { id: string; slug: string; name: string; city: string; photo: string | null }
  check_in: string
  check_out: string
  rooms: RoomSelection[]
  addons: { addon_id: string; quantity: number }[]
  special_requests: string
  request_tags: string[]
}

const KEY = 'hms-checkout-draft'

export function saveDraft(draft: CheckoutDraft) {
  try {
    sessionStorage.setItem(KEY, JSON.stringify(draft))
  } catch {
    /* ignore */
  }
}

export function loadDraft(): CheckoutDraft | null {
  try {
    const raw = sessionStorage.getItem(KEY)
    return raw ? (JSON.parse(raw) as CheckoutDraft) : null
  } catch {
    return null
  }
}

export function clearDraft() {
  try {
    sessionStorage.removeItem(KEY)
  } catch {
    /* ignore */
  }
}
