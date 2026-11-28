import { keepPreviousData, useQuery } from '@tanstack/react-query'

import type {
  Availability,
  HotelDetail,
  Party,
  Place,
  ReviewList,
  SearchResult,
} from '@/features/hotels/types'
import { apiFetch } from '@/lib/api'

export function roomsParam(rooms: Party[]): string {
  return JSON.stringify(rooms.map((r) => ({ adults: r.adults, children: r.children })))
}

function qs(params: Record<string, string | number | boolean | null | undefined>): string {
  const out = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) {
    if (v === undefined || v === null || v === '' || v === false) continue
    out.set(k, String(v))
  }
  return out.toString()
}

export function usePlaceSuggestions(q: string) {
  return useQuery({
    queryKey: ['places', q],
    queryFn: () => apiFetch<Place[]>(`/api/v1/places/suggest?${qs({ q })}`),
    enabled: q.trim().length >= 2,
    staleTime: 5 * 60_000,
  })
}

export interface SearchQuery {
  q?: string
  lat?: number
  lng?: number
  radius_km?: number
  user_lat?: number
  user_lng?: number
  check_in: string
  check_out: string
  rooms: Party[]
  min_price?: number
  max_price?: number
  stars?: string
  min_rating?: number
  property_types?: string
  amenities?: string
  meal_plans?: string
  free_cancellation?: boolean
  couple_friendly?: boolean
  pet_friendly?: boolean
  accessible?: boolean
  pay_at_hotel?: boolean
  sort?: string
  page?: number
}

export function useHotelSearch(query: SearchQuery | null) {
  return useQuery({
    queryKey: ['search', query],
    queryFn: () => {
      const { rooms, ...rest } = query!
      return apiFetch<SearchResult>(
        `/api/v1/hotels/search?${qs({ ...rest, rooms: roomsParam(rooms) })}`,
      )
    },
    enabled: !!query && !!(query.q || query.lat !== undefined),
    placeholderData: keepPreviousData,
  })
}

export interface FeaturedHotel {
  id: string
  slug: string
  name: string
  city: string
  star_category: number
  rating_avg: number
  rating_count: number
  photos: string[]
  from_price: number | null
}

export function useFeatured() {
  return useQuery({
    queryKey: ['featured'],
    queryFn: () => apiFetch<FeaturedHotel[]>('/api/v1/hotels/featured'),
    staleTime: 5 * 60_000,
  })
}

export function useHotel(slug: string, coords?: { lat: number; lng: number } | null) {
  return useQuery({
    queryKey: ['hotel', slug, coords?.lat, coords?.lng],
    queryFn: () =>
      apiFetch<HotelDetail>(
        `/api/v1/hotels/${slug}?${qs({ user_lat: coords?.lat, user_lng: coords?.lng })}`,
      ),
  })
}

export function useAvailability(
  hotelId: string | undefined,
  checkIn: string,
  checkOut: string,
  rooms: Party[],
) {
  return useQuery({
    queryKey: ['availability', hotelId, checkIn, checkOut, rooms],
    queryFn: () =>
      apiFetch<Availability>(
        `/api/v1/hotels/${hotelId}/availability?${qs({
          check_in: checkIn,
          check_out: checkOut,
          rooms: roomsParam(rooms),
        })}`,
      ),
    enabled: !!hotelId && !!checkIn && !!checkOut,
    placeholderData: keepPreviousData,
  })
}

export function useReviews(
  hotelId: string | undefined,
  filters: { sort: string; rating?: number; traveller_type?: string; page: number },
) {
  return useQuery({
    queryKey: ['reviews', hotelId, filters],
    queryFn: () =>
      apiFetch<ReviewList>(`/api/v1/hotels/${hotelId}/reviews?${qs({ ...filters, page_size: 6 })}`),
    enabled: !!hotelId,
    placeholderData: keepPreviousData,
  })
}
