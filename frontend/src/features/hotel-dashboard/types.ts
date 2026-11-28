export interface Amenity {
  id: string
  code: string
  name: string
  category: string
  icon: string | null
}

export interface Policy {
  id: string
  code: string
  name: string
  description: string
  rules: Record<string, number>[]
  is_refundable: boolean
}

export interface Photo {
  id: string
  url: string
  caption: string | null
  sort_order: number
  room_type_id: string | null
}

export interface RatePlan {
  id: string
  room_type_id: string
  name: string
  meal_plan: string
  refundable: boolean
  cancellation_policy_id: string
  meal_price_per_person: number
  discount_pct: number
  is_active: boolean
  cancellation_policy: Policy
}

export interface RoomType {
  id: string
  name: string
  category: string
  description: string
  size_sqft: number | null
  bed_type: string
  max_adults: number
  max_children: number
  max_occupancy: number
  extra_beds_allowed: number
  base_price: number
  extra_adult_price: number
  extra_bed_price: number
  is_active: boolean
  amenities: Amenity[]
  rate_plans: RatePlan[]
  photos: Photo[]
  room_count: number
}

export interface Room {
  id: string
  room_type_id: string
  room_number: string
  floor: number
  view: string
  smoking: boolean
  accessible: boolean
  status: string
  housekeeping_status: string
}

export interface FloorBand {
  id?: string
  code: string
  label: string
  min_floor: number
  max_floor: number
  multiplier_pct: number
}

export interface Addon {
  id: string
  name: string
  description: string
  pricing_unit: string
  price: number
  is_active: boolean
}

export interface HotelProfile {
  id: string
  name: string
  slug: string
  description: string
  star_category: number
  property_type: string
  address_line: string
  city: string
  state: string
  pincode: string
  lat: number | null
  lng: number | null
  contact_phone: string | null
  contact_email: string | null
  check_in_time: string
  check_out_time: string
  policies: Record<string, string>
  couple_friendly: boolean
  local_id_accepted: boolean
  pet_friendly: boolean
  accessible: boolean
  gstin: string | null
  registration_number: string | null
  status: string
  rejection_reason: string | null
  weekend_multiplier_pct: number
  pay_at_hotel_enabled: boolean
  part_pay_enabled: boolean
  part_pay_pct: number
  bank_details: Record<string, string>
  commission_pct: number | null
  rating_avg: number
  rating_count: number
  amenities: Amenity[]
  photos: Photo[]
}

export interface Onboarding {
  status: string
  checklist: Record<string, boolean>
  can_submit: boolean
  rejection_reason: string | null
}
