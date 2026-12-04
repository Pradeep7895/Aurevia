export interface BookingSummary {
  code: string
  status: string
  hotel_id: string
  hotel_name: string
  hotel_slug: string
  hotel_city: string
  hotel_photo: string | null
  check_in: string
  check_out: string
  nights: number
  rooms_count: number
  adults: number
  children: number
  total: number
  amount_paid: number
  created_at: string
  can_review: boolean
  reviewed: boolean
  guest_name: string | null
  guest_risk?: GuestRisk
}

export interface GuestRisk {
  level: 'low' | 'medium' | 'high'
  reasons: string[]
  no_shows: number
  cancellations: number
  stays: number
}

export interface BookingDetail extends BookingSummary {
  id: string
  payment_option: string
  source: string
  subtotal: number
  discount: number
  tax: number
  amount_payable_now: number
  amount_refunded: number
  extra_charges: number
  balance_due: number
  price_breakdown: { addons?: { name: string; quantity: number; total: number }[] }
  cancellation_policy: { name?: string; description?: string; free_until?: string | null }
  special_requests: string | null
  request_tags: string[]
  guest_details: { name?: string; email?: string; phone?: string }
  gst_details: { gstin?: string; company_name?: string } | null
  traveller_type: string | null
  hold_expires_at: string | null
  confirmed_at: string | null
  cancelled_at: string | null
  cancel_reason: string | null
  checked_in_at: string | null
  checked_out_at: string | null
  id_verification: { id_type: string; id_last4: string } | null
  rooms: {
    id: string
    room_type_id: string
    room_type_name: string | null
    rate_plan_name: string | null
    meal_plan: string | null
    floor_band: string | null
    floor_guaranteed: boolean
    room_id: string | null
    room_number: string | null
    floor: number | null
    adults: number
    children_ages: number[]
    extra_beds: number
    nightly_prices: { date: string; price: number }[]
    subtotal: number
  }[]
  addons: { name: string; quantity: number; total: number }[]
  hotel: {
    id: string
    name: string
    slug: string
    address: string
    city: string
    phone: string | null
    email: string | null
    check_in_time: string
    check_out_time: string
    policies: Record<string, string>
  }
  payments: {
    id: string
    purpose: string
    amount: number
    status: string
    method: string | null
    created_at: string
  }[]
  refunds: { id: string; amount: number; status: string; reason: string; created_at: string }[]
  events: { from: string | null; to: string; reason: string | null; at: string }[]
  folio: { description: string; amount: number; at: string }[]
}

export interface ChangePreview {
  check_in: string
  check_out: string
  nights: number
  old_total: number
  new_total: number
  difference: number
  refund_amount: number
  due_at_hotel: number
}

export interface CancelPreview {
  can_cancel: boolean
  reason?: string
  refund_amount: number
  amount_paid: number
  rule: Record<string, number> | null
  policy_name: string | null
}
