import { useQuery } from '@tanstack/react-query'
import { List, Map as MapIcon, RotateCcw, SearchX, SlidersHorizontal } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router'

import { HotelMap, type MapPoint } from '@/components/map'
import { EmptyState, ErrorState } from '@/components/states'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { Sheet, SheetContent, SheetTitle, SheetTrigger } from '@/components/ui/sheet'
import { Skeleton } from '@/components/ui/skeleton'
import { type SearchQuery, useHotelSearch } from '@/features/hotels/api'
import { HotelCard } from '@/features/search/HotelCard'
import { SearchBar } from '@/features/search/SearchBar'
import { useToggleWishlist, useWishlist } from '@/features/wishlist/api'
import { apiFetch } from '@/lib/api'
import { formatINR } from '@/lib/format'
import { cn } from '@/lib/utils'
import { useAuthStore } from '@/stores/auth'
import { useLocationStore } from '@/stores/location'
import { decodeRooms, encodeRooms, useTripStore } from '@/stores/trip'

const SORTS = [
  { value: 'recommended', label: 'Recommended' },
  { value: 'distance', label: 'Distance' },
  { value: 'price_asc', label: 'Price: low to high' },
  { value: 'price_desc', label: 'Price: high to low' },
  { value: 'rating', label: 'Top rated' },
  { value: 'popularity', label: 'Most booked' },
]
const PROPERTY_TYPES = ['hotel', 'resort', 'homestay', 'hostel', 'villa', 'apartment']
const MEALS = [
  { value: 'CP', label: 'Breakfast' },
  { value: 'MAP', label: 'Breakfast + dinner' },
  { value: 'AP', label: 'All meals' },
]
const FLAGS = [
  { key: 'free_cancellation', label: 'Free cancellation' },
  { key: 'couple_friendly', label: 'Couple-friendly' },
  { key: 'pay_at_hotel', label: 'Pay at hotel' },
  { key: 'pet_friendly', label: 'Pet-friendly' },
  { key: 'accessible', label: 'Wheelchair accessible' },
]

function csvToggle(current: string | null, value: string): string {
  const set = new Set((current ?? '').split(',').filter(Boolean))
  if (set.has(value)) set.delete(value)
  else set.add(value)
  return [...set].join(',')
}

function Filters({
  params,
  set,
}: {
  params: URLSearchParams
  set: (k: string, v: string | null) => void
}) {
  const { data: amenities = [] } = useQuery({
    queryKey: ['amenities'],
    queryFn: () =>
      apiFetch<{ code: string; name: string; category: string }[]>('/api/v1/amenities'),
    staleTime: Infinity,
  })
  const [minP, setMinP] = useState(params.get('min') ?? '')
  const [maxP, setMaxP] = useState(params.get('max') ?? '')
  const has = (k: string, v: string) => (params.get(k) ?? '').split(',').includes(v)

  return (
    <div className="grid gap-6 text-sm">
      <section>
        <h3 className="mb-2 font-semibold">Price per night (₹)</h3>
        <form
          className="flex items-center gap-2"
          onSubmit={(e) => {
            e.preventDefault()
            set('min', minP || null)
            set('max', maxP || null)
          }}
        >
          <Input
            inputMode="numeric"
            placeholder="Min"
            value={minP}
            onChange={(e) => setMinP(e.target.value.replace(/\D/g, ''))}
            aria-label="Minimum price"
          />
          <span className="text-muted-foreground">–</span>
          <Input
            inputMode="numeric"
            placeholder="Max"
            value={maxP}
            onChange={(e) => setMaxP(e.target.value.replace(/\D/g, ''))}
            aria-label="Maximum price"
          />
          <Button type="submit" variant="outline" size="sm">
            Go
          </Button>
        </form>
      </section>
      <section>
        <h3 className="mb-2 font-semibold">Guest rating</h3>
        <div className="flex flex-wrap gap-2">
          {['3.5', '4', '4.5'].map((r) => (
            <button
              key={r}
              type="button"
              aria-pressed={params.get('rating') === r}
              onClick={() => set('rating', params.get('rating') === r ? null : r)}
              className={cn(
                'rounded-full border px-3 py-1 text-xs font-semibold',
                params.get('rating') === r
                  ? 'border-primary bg-primary/10 text-primary'
                  : 'hover:bg-muted',
              )}
            >
              {r}+
            </button>
          ))}
        </div>
      </section>
      <section>
        <h3 className="mb-2 font-semibold">Star category</h3>
        <div className="flex flex-wrap gap-2">
          {['2', '3', '4', '5'].map((s) => (
            <button
              key={s}
              type="button"
              aria-pressed={has('stars', s)}
              onClick={() => set('stars', csvToggle(params.get('stars'), s) || null)}
              className={cn(
                'rounded-full border px-3 py-1 text-xs font-semibold',
                has('stars', s) ? 'border-primary bg-primary/10 text-primary' : 'hover:bg-muted',
              )}
            >
              {s}★
            </button>
          ))}
        </div>
      </section>
      <section className="grid gap-2">
        <h3 className="font-semibold">Popular filters</h3>
        {FLAGS.map(({ key, label }) => (
          <label key={key} className="flex items-center gap-2">
            <Checkbox
              checked={params.get(key) === '1'}
              onCheckedChange={(c) => set(key, c ? '1' : null)}
            />
            {label}
          </label>
        ))}
      </section>
      <section className="grid gap-2">
        <h3 className="font-semibold">Meals</h3>
        {MEALS.map(({ value, label }) => (
          <label key={value} className="flex items-center gap-2">
            <Checkbox
              checked={has('meals', value)}
              onCheckedChange={() => set('meals', csvToggle(params.get('meals'), value) || null)}
            />
            {label}
          </label>
        ))}
      </section>
      <section className="grid gap-2">
        <h3 className="font-semibold">Property type</h3>
        {PROPERTY_TYPES.map((t) => (
          <label key={t} className="flex items-center gap-2 capitalize">
            <Checkbox
              checked={has('types', t)}
              onCheckedChange={() => set('types', csvToggle(params.get('types'), t) || null)}
            />
            {t}
          </label>
        ))}
      </section>
      <section className="grid gap-2">
        <h3 className="font-semibold">Amenities</h3>
        {amenities
          .filter((a) =>
            [
              'wifi',
              'parking',
              'pool',
              'gym',
              'restaurant',
              'spa',
              'ac',
              'airport_shuttle',
              'beach_access',
              'kids_play',
            ].includes(a.code),
          )
          .map((a) => (
            <label key={a.code} className="flex items-center gap-2">
              <Checkbox
                checked={has('amenities', a.code)}
                onCheckedChange={() =>
                  set('amenities', csvToggle(params.get('amenities'), a.code) || null)
                }
              />
              {a.name}
            </label>
          ))}
      </section>
    </div>
  )
}

export function SearchPage() {
  const [params, setParams] = useSearchParams()
  const navigate = useNavigate()
  const [hovered, setHovered] = useState<string | null>(null)
  const [view, setView] = useState<'list' | 'map'>('list')
  const [movedTo, setMovedTo] = useState<{ lat: number; lng: number } | null>(null)
  const userCoords = useLocationStore((s) => s.coords)
  const user = useAuthStore((s) => s.user)
  const { data: wishlist = [] } = useWishlist()
  const toggleWish = useToggleWishlist()
  const saved = useMemo(() => new Set(wishlist.map((w) => w.hotel_id)), [wishlist])

  const rooms = useMemo(() => decodeRooms(params.get('rooms')), [params])
  const checkIn = params.get('ci') ?? useTripStore.getState().checkIn
  const checkOut = params.get('co') ?? useTripStore.getState().checkOut

  // keep the search bar in sync with the URL (shared links, back button)
  useEffect(() => {
    const t = useTripStore.getState()
    const place = params.get('place')
    const lat = params.get('lat')
    const lng = params.get('lng')
    if (place)
      t.setDestination({
        label: place,
        lat: lat ? Number(lat) : undefined,
        lng: lng ? Number(lng) : undefined,
        nearMe: params.get('near') === '1',
      })
    t.setDates(checkIn, checkOut)
    t.setRooms(rooms)
  }, [params, checkIn, checkOut, rooms])

  const set = (k: string, v: string | null) => {
    const next = new URLSearchParams(params)
    if (v === null || v === '') next.delete(k)
    else next.set(k, v)
    next.delete('page')
    setParams(next, { replace: true })
  }

  const query: SearchQuery | null = useMemo(() => {
    const lat = params.get('lat')
    const lng = params.get('lng')
    const place = params.get('place')
    if (!lat && !place) return null
    return {
      q: lat ? undefined : (place ?? undefined),
      lat: lat ? Number(lat) : undefined,
      lng: lng ? Number(lng) : undefined,
      radius_km: params.get('near') === '1' ? 10 : 20,
      user_lat: userCoords?.lat,
      user_lng: userCoords?.lng,
      check_in: checkIn,
      check_out: checkOut,
      rooms,
      min_price: params.get('min') ? Number(params.get('min')) * 100 : undefined,
      max_price: params.get('max') ? Number(params.get('max')) * 100 : undefined,
      stars: params.get('stars') ?? undefined,
      min_rating: params.get('rating') ? Number(params.get('rating')) : undefined,
      property_types: params.get('types') ?? undefined,
      amenities: params.get('amenities') ?? undefined,
      meal_plans: params.get('meals') ?? undefined,
      free_cancellation: params.get('free_cancellation') === '1',
      couple_friendly: params.get('couple_friendly') === '1',
      pet_friendly: params.get('pet_friendly') === '1',
      accessible: params.get('accessible') === '1',
      pay_at_hotel: params.get('pay_at_hotel') === '1',
      sort: params.get('sort') ?? (params.get('near') === '1' ? 'distance' : 'recommended'),
      page: Number(params.get('page') ?? 1),
    }
  }, [params, checkIn, checkOut, rooms, userCoords])

  const { data, isPending, isFetching, error, refetch } = useHotelSearch(query)
  const hotelHref = (slug: string) =>
    `/hotels/${slug}?ci=${checkIn}&co=${checkOut}&rooms=${encodeURIComponent(encodeRooms(rooms))}`

  const points: MapPoint[] = useMemo(() => {
    const pts: MapPoint[] = (data?.items ?? [])
      .filter((h) => h.lat !== null && h.lng !== null && h.available)
      .map((h) => ({
        id: h.id,
        lat: h.lat!,
        lng: h.lng!,
        label: h.from_price ? formatINR(h.from_price) : h.name,
        highlighted: hovered === h.id,
        title: h.name,
      }))
    if (userCoords)
      pts.push({
        id: 'me',
        lat: userCoords.lat,
        lng: userCoords.lng,
        label: '',
        kind: 'user',
        title: 'You are here',
      })
    return pts
  }, [data, hovered, userCoords])

  const filterCount = [
    'min',
    'max',
    'rating',
    'stars',
    'types',
    'amenities',
    'meals',
    ...FLAGS.map((f) => f.key),
  ].filter((k) => params.get(k)).length

  return (
    <div className="mx-auto w-full max-w-[2200px] px-4 py-6 sm:px-6 lg:px-10 2xl:px-14">
      <SearchBar compact />
      <div className="mt-6 grid gap-6 lg:grid-cols-[240px_1fr] 2xl:grid-cols-[260px_1fr]">
        <aside className="hidden lg:block">
          <div className="sticky top-24 max-h-[calc(100dvh-7rem)] overflow-auto pr-2">
            <div className="mb-4 flex items-center justify-between">
              <h2 className="font-bold">Filters</h2>
              {filterCount ? (
                <button
                  type="button"
                  className="text-primary text-xs font-semibold"
                  onClick={() =>
                    navigate(
                      `/search?${new URLSearchParams([...params].filter(([k]) => ['place', 'lat', 'lng', 'near', 'ci', 'co', 'rooms'].includes(k))).toString()}`,
                      { replace: true },
                    )
                  }
                >
                  Clear all
                </button>
              ) : null}
            </div>
            <Filters params={params} set={set} />
          </div>
        </aside>
        <section aria-label="Search results" className="min-w-0">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <div>
              <h1 className="text-xl font-bold tracking-tight">
                {params.get('near') === '1'
                  ? 'Hotels near you'
                  : `Hotels in ${params.get('place') ?? '…'}`}
              </h1>
              <p className="text-muted-foreground text-sm" aria-live="polite">
                {data
                  ? `${data.total} available${data.sold_out ? ` · ${data.sold_out} sold out` : ''}`
                  : isPending && query
                    ? 'Searching…'
                    : ''}
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <Sheet>
                <SheetTrigger asChild>
                  <Button variant="outline" size="sm" className="lg:hidden">
                    <SlidersHorizontal /> Filters{filterCount ? ` (${filterCount})` : ''}
                  </Button>
                </SheetTrigger>
                <SheetContent side="left" className="w-80 overflow-auto p-5">
                  <SheetTitle className="mb-4">Filters</SheetTitle>
                  <Filters params={params} set={set} />
                </SheetContent>
              </Sheet>
              <Label htmlFor="sort" className="sr-only">
                Sort
              </Label>
              <Select
                value={query?.sort ?? 'recommended'}
                onValueChange={(val) => set('sort', val)}
              >
                <SelectTrigger
                  id="sort"
                  size="sm"
                  className="h-8 min-w-[155px] text-xs font-semibold"
                >
                  <SelectValue placeholder="Sort" />
                </SelectTrigger>
                <SelectContent align="end" position="popper" className="min-w-[170px]">
                  {SORTS.map((s) => (
                    <SelectItem key={s.value} value={s.value}>
                      {s.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <div className="flex rounded-md border p-0.5 xl:hidden">
                <Button
                  variant={view === 'list' ? 'secondary' : 'ghost'}
                  size="sm"
                  className="h-7"
                  onClick={() => setView('list')}
                  aria-pressed={view === 'list'}
                >
                  <List /> List
                </Button>
                <Button
                  variant={view === 'map' ? 'secondary' : 'ghost'}
                  size="sm"
                  className="h-7"
                  onClick={() => setView('map')}
                  aria-pressed={view === 'map'}
                >
                  <MapIcon /> Map
                </Button>
              </div>
            </div>
          </div>
          <div className="grid gap-6 xl:grid-cols-[1fr_340px] 2xl:grid-cols-[1fr_420px]">
            <div className={cn('grid content-start gap-4', view === 'map' && 'hidden xl:grid')}>
              {!query ? (
                <EmptyState
                  icon={SearchX}
                  title="Where to?"
                  description="Pick a destination above, or choose “Hotels near me”."
                />
              ) : error ? (
                <ErrorState error={error} onRetry={() => void refetch()} />
              ) : isPending ? (
                Array.from({ length: 3 }).map((_, i) => (
                  <div
                    key={i}
                    className="bg-card grid gap-4 rounded-2xl border p-3 sm:grid-cols-[220px_1fr] lg:grid-cols-[200px_1fr] xl:grid-cols-[210px_1fr] 2xl:grid-cols-[240px_1fr]"
                  >
                    <Skeleton className="aspect-[4/3] min-h-44 w-full rounded-xl sm:aspect-auto sm:h-full" />
                    <div className="flex flex-col justify-between space-y-3 py-1">
                      <div className="space-y-2">
                        <Skeleton className="h-4 w-20 rounded-md" />
                        <Skeleton className="h-6 w-3/5 rounded-md" />
                        <Skeleton className="h-4 w-2/5 rounded-md" />
                      </div>
                      <div className="flex items-end justify-between pt-4">
                        <Skeleton className="h-4 w-28 rounded-md" />
                        <Skeleton className="h-7 w-24 rounded-md" />
                      </div>
                    </div>
                  </div>
                ))
              ) : data && data.items.length === 0 ? (
                <EmptyState
                  icon={SearchX}
                  title="No hotels match"
                  description="Try different dates, fewer filters or a wider area."
                  action={
                    filterCount ? (
                      <Button
                        variant="outline"
                        onClick={() =>
                          navigate(
                            `/search?${new URLSearchParams([...params].filter(([k]) => ['place', 'lat', 'lng', 'near', 'ci', 'co', 'rooms'].includes(k))).toString()}`,
                          )
                        }
                      >
                        <RotateCcw /> Clear filters
                      </Button>
                    ) : undefined
                  }
                />
              ) : (
                <div
                  className={cn(
                    'grid gap-4 transition-opacity min-[1850px]:grid-cols-2',
                    isFetching && 'opacity-60',
                  )}
                >
                  {data?.items.map((h) => (
                    <HotelCard
                      key={h.id}
                      hotel={h}
                      href={hotelHref(h.slug)}
                      highlighted={hovered === h.id}
                      onHover={setHovered}
                      wishlisted={saved.has(h.id)}
                      onToggleWishlist={
                        user?.role === 'guest'
                          ? () => toggleWish.mutate({ hotelId: h.id, saved: saved.has(h.id) })
                          : undefined
                      }
                    />
                  ))}
                  {data && data.total > data.page * data.page_size ? (
                    <Button variant="outline" onClick={() => set('page', String(data.page + 1))}>
                      Show more
                    </Button>
                  ) : null}
                </div>
              )}
            </div>
            <div className={cn('relative xl:block', view === 'list' && 'hidden')}>
              <div className="sticky top-24 h-[70dvh] overflow-hidden rounded-2xl border xl:h-[calc(100dvh-8rem)]">
                <HotelMap
                  points={points}
                  onSelect={(id) => {
                    const h = data?.items.find((x) => x.id === id)
                    if (h) navigate(hotelHref(h.slug))
                  }}
                  onMove={setMovedTo}
                  className="size-full"
                />
                {movedTo ? (
                  <Button
                    size="sm"
                    className="absolute top-3 left-1/2 z-[500] -translate-x-1/2 shadow-lg"
                    onClick={() => {
                      const next = new URLSearchParams(params)
                      next.set('lat', movedTo.lat.toFixed(5))
                      next.set('lng', movedTo.lng.toFixed(5))
                      next.set('place', 'Map area')
                      next.delete('near')
                      setParams(next)
                      setMovedTo(null)
                    }}
                  >
                    Search this area
                  </Button>
                ) : null}
              </div>
            </div>
          </div>
        </section>
      </div>
    </div>
  )
}
