export interface Party {
  adults: number
  children: number[]
}

export interface SearchItem {
  id: string
  slug: string
  name: string
  city: string
  address: string
  star_category: number
  property_type: string
  rating_avg: number
  rating_count: number
  bayesian_score: number
  distance_km: number | null
  distance_from_user_km: number | null
  couple_friendly: boolean
  pay_at_hotel: boolean
  featured: boolean
  amenities: string[]
  photos: string[]
  popularity: number
  available: boolean
  from_price: number | null
  total_price: number | null
  room_type: string | null
  meal_plans: string[]
  free_cancellation: boolean
  rooms_left: number | null
  breakfast_available: boolean
  lat: number | null
  lng: number | null
}

export interface SearchResult {
  items: SearchItem[]
  total: number
  sold_out: number
  page: number
  page_size: number
  center: { lat: number; lng: number } | null
  check_in: string
  check_out: string
}

export interface Place {
  type: 'city' | 'landmark' | 'hotel'
  label: string
  sublabel: string
  lat: number
  lng: number
  slug?: string
}

export interface HotelDetail {
  id: string
  slug: string
  name: string
  description: string
  star_category: number
  property_type: string
  address: string
  city: string
  state: string
  pincode: string
  lat: number | null
  lng: number | null
  distance_from_user_km: number | null
  contact_phone: string | null
  check_in_time: string
  check_out_time: string
  policies: Record<string, string>
  couple_friendly: boolean
  local_id_accepted: boolean
  pet_friendly: boolean
  accessible: boolean
  pay_at_hotel: boolean
  part_pay: boolean
  part_pay_pct: number
  rating_avg: number
  rating_count: number
  sub_ratings: Record<string, number>
  deals?: { name: string; discount_pct: number; description: string }[]
  ai_review_summary: {
    summary?: string
    pros?: string[]
    cons?: string[]
    best_for?: string[]
  } | null
  photos: { url: string; caption: string | null }[]
  amenities: Record<string, { code: string; name: string; icon: string | null }[]>
  landmarks: { name: string; kind: string; distance_km: number; lat: number; lng: number }[]
  addons: { id: string; name: string; description: string; pricing_unit: string; price: number }[]
}

export interface PlanPrice {
  rate_plan_id: string
  name: string
  meal_plan: string
  refundable: boolean
  policy: string
  policy_description: string
  total: number
  avg_nightly: number
}

export interface BandAvailability {
  code: string
  label: string
  multiplier_pct: number
  available: number
  plans: PlanPrice[]
}

export interface RoomTypeAvailability {
  room_type_id: string
  name: string
  category: string
  description: string
  size_sqft: number | null
  bed_type: string
  max_adults: number
  max_children: number
  max_occupancy: number
  extra_beds_allowed: number
  amenities: { code: string; name: string; icon: string | null }[]
  photos: string[]
  available: number
  restriction: string | null
  fits: boolean[]
  occupancy_note: string | null
  extra_beds_needed: number | null
  from_price: number | null
  bands: BandAvailability[]
}

export interface Availability {
  hotel_id: string
  check_in: string
  check_out: string
  nights: number
  room_types: RoomTypeAvailability[]
  suggestions: {
    rooms: {
      room_type_id: string
      room_type_name: string
      adults: number
      children_ages: number[]
    }[]
    nightly_total: number
  }[]
}

export interface RoomSelection {
  room_type_id: string
  rate_plan_id: string
  floor_band: string | null
  adults: number
  children_ages: number[]
}

export interface Quote {
  hotel_id: string
  nights: number
  rooms: {
    room_type_id: string
    room_type_name: string
    rate_plan_id: string
    rate_plan_name: string
    meal_plan: string
    refundable: boolean
    floor_band: string
    floor_band_label: string
    floor_guaranteed: boolean
    adults: number
    children_ages: number[]
    extra_beds: number
    nights: { date: string; price: number }[]
    subtotal: number
    tax: number
  }[]
  addons: {
    addon_id: string
    name: string
    quantity: number
    unit: string
    unit_price: number
    total: number
  }[]
  room_subtotal: number
  addons_subtotal: number
  subtotal: number
  discount: number
  coupon_code: string | null
  points_used?: number
  points_discount?: number
  deal?: { name: string; discount_pct: number; amount: number } | null
  tax: number
  total: number
  payable_now: number
  due_at_hotel: number
  cancellation: {
    policy_id: string
    code: string
    name: string
    description: string
    rules: Record<string, number>[]
    is_refundable: boolean
    free_until: string | null
  }
}

export interface Review {
  id: string
  hotel_id: string
  author: string
  overall: number
  cleanliness: number
  location: number
  staff: number
  comfort: number
  value: number
  food: number | null
  title: string
  body: string
  traveller_type: string | null
  helpful_count: number
  helpful_by_me: boolean
  status: string
  photos: string[]
  reply: { body: string; at: string } | null
  created_at: string
}

export interface ReviewList {
  items: Review[]
  total: number
  page: number
  page_size: number
  distribution: Record<string, number>
}
