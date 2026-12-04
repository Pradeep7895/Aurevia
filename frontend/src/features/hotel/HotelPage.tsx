import { useQuery } from '@tanstack/react-query'
import {
  Accessibility,
  Clock,
  Heart,
  Info,
  Loader2,
  MapPin,
  Minus,
  Navigation,
  PawPrint,
  Plus,
  Share2,
  ShieldCheck,
  TicketPercent,
} from 'lucide-react'
import { useMemo, useState } from 'react'
import { useNavigate, useParams, useSearchParams } from 'react-router'
import { toast } from 'sonner'

import { HotelMap } from '@/components/map'
import { RatingPill, Stars } from '@/components/rating'
import { ErrorState } from '@/components/states'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Checkbox } from '@/components/ui/checkbox'
import { Skeleton } from '@/components/ui/skeleton'
import { Textarea } from '@/components/ui/textarea'
import { useAvailability, useHotel } from '@/features/hotels/api'
import type { Party, Quote, RoomSelection } from '@/features/hotels/types'
import { Gallery } from '@/features/hotel/Gallery'
import { QuestionsSection } from '@/features/hotel/QuestionsSection'
import { ReviewsSection } from '@/features/hotel/ReviewsSection'
import { RoomPicker } from '@/features/hotel/RoomPicker'
import { DateRangeField } from '@/features/search/DateRangeField'
import { GuestSelector } from '@/features/search/GuestSelector'
import { useToggleWishlist, useWishlist } from '@/features/wishlist/api'
import { ApiError, apiFetch } from '@/lib/api'
import { formatINR, MEAL_LABEL, titleCase } from '@/lib/format'
import { useAuthStore } from '@/stores/auth'
import { saveDraft } from '@/stores/checkout'
import { useLocationStore } from '@/stores/location'
import { decodeRooms, encodeRooms, useTripStore } from '@/stores/trip'

const REQUEST_TAGS = [
  'High floor',
  'Quiet room',
  'Near lift',
  'Twin beds',
  'Early check-in',
  'Late check-out',
]
const UNIT_LABEL: Record<string, string> = {
  per_stay: 'per stay',
  per_night: 'per night',
  per_person: 'per person',
  per_person_night: 'per person / night',
}

export function HotelPage() {
  const { slug = '' } = useParams()
  const [params, setParams] = useSearchParams()
  const navigate = useNavigate()
  const user = useAuthStore((s) => s.user)
  const coords = useLocationStore((s) => s.coords)
  const trip = useTripStore()
  const checkIn = params.get('ci') ?? trip.checkIn
  const checkOut = params.get('co') ?? trip.checkOut
  const rooms = useMemo(
    () => (params.get('rooms') ? decodeRooms(params.get('rooms')) : trip.rooms),
    [params, trip.rooms],
  )

  const { data: hotel, isPending, error, refetch } = useHotel(slug, coords)
  const {
    data: availability,
    isFetching: availFetching,
    error: availError,
  } = useAvailability(hotel?.id, checkIn, checkOut, rooms)
  const { data: wishlist = [] } = useWishlist()
  const toggleWish = useToggleWishlist()
  const saved = !!hotel && wishlist.some((w) => w.hotel_id === hotel.id)

  const [slotState, setSlot] = useState(0)
  const stayKey = `${encodeRooms(rooms)}|${checkIn}|${checkOut}`
  const [selState, setSelState] = useState<{ key: string; items: (RoomSelection | null)[] }>({
    key: '',
    items: [],
  })
  // a new stay (dates/guests) starts with nothing selected
  const selections = selState.key === stayKey ? selState.items : rooms.map(() => null)
  const setSelections = (update: (cur: (RoomSelection | null)[]) => (RoomSelection | null)[]) =>
    setSelState({ key: stayKey, items: update(selections) })
  const slot = Math.min(slotState, rooms.length - 1)
  const [addons, setAddons] = useState<Record<string, number>>({})
  const [tags, setTags] = useState<string[]>([])
  const [requests, setRequests] = useState('')

  const updateUrl = (ci: string, co: string, r: Party[]) => {
    const next = new URLSearchParams(params)
    next.set('ci', ci)
    next.set('co', co)
    next.set('rooms', encodeRooms(r))
    setParams(next, { replace: true })
    trip.setDates(ci, co)
    trip.setRooms(r)
  }

  const complete = selections.length === rooms.length && selections.every(Boolean)
  const quoteBody =
    complete && hotel
      ? {
          hotel_id: hotel.id,
          check_in: checkIn,
          check_out: checkOut,
          rooms: selections as RoomSelection[],
          addons: Object.entries(addons)
            .filter(([, q]) => q > 0)
            .map(([addon_id, quantity]) => ({ addon_id, quantity })),
        }
      : null
  const quote = useQuery({
    queryKey: ['quote', quoteBody],
    queryFn: () => apiFetch<Quote>('/api/v1/pricing/quote', { method: 'POST', body: quoteBody }),
    enabled: !!quoteBody,
    retry: false,
  })

  if (isPending) {
    return (
      <div className="mx-auto w-full max-w-[2200px] px-4 py-8 sm:px-6 lg:px-10 2xl:px-14">
        <Skeleton className="h-8 w-80" />
        <Skeleton className="mt-6 h-96 rounded-2xl" />
      </div>
    )
  }
  if (error || !hotel) {
    return (
      <div className="mx-auto max-w-3xl px-4 py-16">
        <ErrorState
          error={error ?? new ApiError(404, 'NOT_FOUND', 'Hotel not found')}
          onRetry={() => void refetch()}
        />
      </div>
    )
  }

  const select = (
    i: number,
    sel: { room_type_id: string; rate_plan_id: string; floor_band: string | null },
  ) => {
    const party = rooms[i]!
    setSelections((cur) =>
      cur.map((s, j) =>
        j === i ? { ...sel, adults: party.adults, children_ages: party.children } : s,
      ),
    )
    const nextEmpty = selections.findIndex((s, j) => j !== i && !s)
    if (nextEmpty >= 0) setSlot(nextEmpty)
  }

  const reserve = () => {
    if (!quoteBody || !quote.data) return
    saveDraft({
      hotel: {
        id: hotel.id,
        slug: hotel.slug,
        name: hotel.name,
        city: hotel.city,
        photo: hotel.photos[0]?.url ?? null,
      },
      check_in: checkIn,
      check_out: checkOut,
      rooms: quoteBody.rooms,
      addons: quoteBody.addons,
      special_requests: requests,
      request_tags: tags,
    })
    if (!user) {
      toast.info('Sign in to complete your booking.')
      navigate(`/signin?next=${encodeURIComponent('/checkout')}`)
      return
    }
    if (user.role !== 'guest') {
      toast.error('Only guest accounts can book stays.')
      return
    }
    navigate('/checkout')
  }

  const share = async () => {
    const url = window.location.href
    try {
      if (navigator.share) await navigator.share({ title: hotel.name, url })
      else {
        await navigator.clipboard.writeText(url)
        toast.success('Link copied')
      }
    } catch {
      /* cancelled */
    }
  }

  const mapPoints = [
    ...(hotel.lat && hotel.lng
      ? [{ id: hotel.id, lat: hotel.lat, lng: hotel.lng, label: hotel.name, highlighted: true }]
      : []),
    ...hotel.landmarks.map((l) => ({
      id: l.name,
      lat: l.lat,
      lng: l.lng,
      label: '',
      kind: 'landmark' as const,
      title: `${l.name} · ${l.distance_km} km`,
    })),
  ]

  return (
    <div className="mx-auto w-full max-w-[2200px] px-4 py-6 pb-28 sm:px-6 lg:px-10 lg:pb-10 2xl:px-14">
      <div className="mb-4 flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="text-muted-foreground flex items-center gap-2 text-sm">
            <Stars count={hotel.star_category} /> {titleCase(hotel.property_type)}
          </div>
          <h1 className="mt-1 text-3xl font-extrabold tracking-tight">{hotel.name}</h1>
          <p className="text-muted-foreground mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
            <span className="flex items-center gap-1">
              <MapPin className="size-3.5" /> {hotel.address}, {hotel.city}
            </span>
            {hotel.distance_from_user_km !== null ? (
              <span className="text-primary flex items-center gap-1 font-semibold">
                <Navigation className="size-3.5" /> {hotel.distance_from_user_km} km from you
              </span>
            ) : null}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <a href="#reviews">
            <RatingPill rating={hotel.rating_avg} count={hotel.rating_count} />
          </a>
          <Button variant="outline" size="icon" onClick={share} aria-label="Share">
            <Share2 />
          </Button>
          {user?.role === 'guest' ? (
            <Button
              variant="outline"
              size="icon"
              aria-label={saved ? 'Remove from wishlist' : 'Save to wishlist'}
              aria-pressed={saved}
              onClick={() => toggleWish.mutate({ hotelId: hotel.id, saved })}
            >
              <Heart className={saved ? 'fill-rose-500 text-rose-500' : ''} />
            </Button>
          ) : null}
        </div>
      </div>

      <Gallery photos={hotel.photos} name={hotel.name} />

      <div className="mt-8 grid gap-10 lg:grid-cols-[1fr_360px] 2xl:grid-cols-[1fr_420px]">
        <div className="grid min-w-0 gap-10">
          <section aria-labelledby="about">
            <h2 id="about" className="text-xl font-bold tracking-tight">
              About this stay
            </h2>
            <p className="text-muted-foreground mt-2 leading-relaxed">{hotel.description}</p>
            <div className="mt-4 flex flex-wrap gap-2">
              <Badge variant="outline">
                <Clock className="size-3" /> Check-in {hotel.check_in_time} · Check-out{' '}
                {hotel.check_out_time}
              </Badge>
              {hotel.couple_friendly ? (
                <Badge variant="success">
                  Couple-friendly{hotel.local_id_accepted ? ' · local ID OK' : ''}
                </Badge>
              ) : null}
              {hotel.pet_friendly ? (
                <Badge variant="outline">
                  <PawPrint className="size-3" /> Pets allowed
                </Badge>
              ) : null}
              {hotel.accessible ? (
                <Badge variant="outline">
                  <Accessibility className="size-3" /> Accessible
                </Badge>
              ) : null}
              {hotel.pay_at_hotel ? <Badge variant="outline">Pay at hotel available</Badge> : null}
            </div>
            {hotel.deals?.length ? (
              <ul className="mt-4 grid gap-2" aria-label="Deals">
                {hotel.deals.map((d) => (
                  <li
                    key={d.name}
                    className="border-success/30 bg-success/10 flex items-start gap-2 rounded-xl border px-3 py-2 text-sm"
                  >
                    <TicketPercent className="text-success mt-0.5 size-4 shrink-0" />
                    <span>
                      <span className="font-semibold">{d.name}:</span> {d.description}. Applied
                      automatically at checkout.
                    </span>
                  </li>
                ))}
              </ul>
            ) : null}
          </section>

          <section aria-labelledby="rooms-title" id="rooms" className="scroll-mt-24">
            <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
              <div>
                <h2 id="rooms-title" className="text-xl font-bold tracking-tight">
                  Choose your room
                </h2>
                <p className="text-muted-foreground text-sm">
                  Pick a room type, floor and meal plan{rooms.length > 1 ? ' for each room' : ''}.
                </p>
              </div>
              {availFetching ? (
                <Loader2
                  className="text-muted-foreground size-4 animate-spin"
                  aria-label="Updating prices"
                />
              ) : null}
            </div>
            {availError ? (
              <ErrorState error={availError} />
            ) : availability ? (
              <RoomPicker
                availability={availability}
                rooms={rooms}
                slot={slot}
                setSlot={setSlot}
                selections={selections}
                onSelect={select}
                onUseSuggestion={(s) => {
                  const newRooms = s.rooms.map((r) => ({
                    adults: r.adults,
                    children: r.children_ages,
                  }))
                  updateUrl(checkIn, checkOut, newRooms)
                }}
              />
            ) : (
              <Skeleton className="h-64 rounded-2xl" />
            )}
          </section>

          {hotel.addons.length ? (
            <section aria-labelledby="addons-title">
              <h2 id="addons-title" className="text-xl font-bold tracking-tight">
                Add extras
              </h2>
              <div className="mt-3 grid gap-2 sm:grid-cols-2 2xl:grid-cols-3">
                {hotel.addons.map((a) => {
                  const q = addons[a.id] ?? 0
                  return (
                    <div
                      key={a.id}
                      className="bg-card flex items-center justify-between gap-3 rounded-xl border p-3"
                    >
                      <div className="min-w-0">
                        <div className="truncate text-sm font-semibold">{a.name}</div>
                        <div className="text-muted-foreground text-xs">
                          {formatINR(a.price)} {UNIT_LABEL[a.pricing_unit]}
                        </div>
                      </div>
                      {q === 0 ? (
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => setAddons({ ...addons, [a.id]: 1 })}
                        >
                          Add
                        </Button>
                      ) : (
                        <div className="flex items-center gap-2">
                          <Button
                            variant="outline"
                            size="icon"
                            className="size-7"
                            aria-label={`Fewer ${a.name}`}
                            onClick={() => setAddons({ ...addons, [a.id]: q - 1 })}
                          >
                            <Minus />
                          </Button>
                          <span className="w-4 text-center text-sm font-semibold">{q}</span>
                          <Button
                            variant="outline"
                            size="icon"
                            className="size-7"
                            aria-label={`More ${a.name}`}
                            onClick={() => setAddons({ ...addons, [a.id]: Math.min(10, q + 1) })}
                          >
                            <Plus />
                          </Button>
                        </div>
                      )}
                    </div>
                  )
                })}
              </div>
              <div className="mt-4">
                <h3 className="text-sm font-semibold">Special requests</h3>
                <div className="mt-2 flex flex-wrap gap-2">
                  {REQUEST_TAGS.map((t) => (
                    <label
                      key={t}
                      className="flex items-center gap-2 rounded-full border px-3 py-1.5 text-sm"
                    >
                      <Checkbox
                        checked={tags.includes(t)}
                        onCheckedChange={(c) =>
                          setTags(c ? [...tags, t] : tags.filter((x) => x !== t))
                        }
                      />
                      {t}
                    </label>
                  ))}
                </div>
                <Textarea
                  className="mt-2"
                  placeholder="Anything else the hotel should know? (not guaranteed)"
                  maxLength={1000}
                  value={requests}
                  onChange={(e) => setRequests(e.target.value)}
                  aria-label="Special requests"
                />
              </div>
            </section>
          ) : null}

          <section aria-labelledby="amenities-title">
            <h2 id="amenities-title" className="text-xl font-bold tracking-tight">
              Amenities
            </h2>
            <div className="mt-3 grid gap-4 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-4">
              {Object.entries(hotel.amenities).map(([cat, items]) => (
                <div key={cat}>
                  <h3 className="text-muted-foreground mb-1 text-xs font-bold tracking-wide uppercase">
                    {cat}
                  </h3>
                  <ul className="grid gap-1 text-sm">
                    {items.map((a) => (
                      <li key={a.code}>{a.name}</li>
                    ))}
                  </ul>
                </div>
              ))}
            </div>
          </section>

          <section aria-labelledby="policies-title">
            <h2 id="policies-title" className="text-xl font-bold tracking-tight">
              House rules
            </h2>
            <dl className="mt-3 grid gap-3 text-sm sm:grid-cols-2">
              {Object.entries(hotel.policies).map(([k, v]) => (
                <div key={k} className="bg-card rounded-xl border p-3">
                  <dt className="font-semibold">{titleCase(k)}</dt>
                  <dd className="text-muted-foreground mt-0.5">{v}</dd>
                </div>
              ))}
            </dl>
          </section>

          <section aria-labelledby="location-title">
            <h2 id="location-title" className="text-xl font-bold tracking-tight">
              Location
            </h2>
            <div className="mt-3 grid gap-4 md:grid-cols-[1fr_260px] 2xl:grid-cols-[1fr_320px]">
              <div className="h-72 overflow-hidden rounded-2xl border">
                <HotelMap points={mapPoints} className="size-full" />
              </div>
              <ul className="grid content-start gap-2 text-sm">
                {hotel.landmarks.map((l) => (
                  <li key={l.name} className="flex justify-between gap-3">
                    <span className="truncate">{l.name}</span>
                    <span className="text-muted-foreground shrink-0 tabular-nums">
                      {l.distance_km} km
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          </section>

          <ReviewsSection hotel={hotel} />
          <QuestionsSection hotelId={hotel.id} />
        </div>

        <aside aria-label="Your booking" className="lg:sticky lg:top-24 lg:self-start">
          <Card className="overflow-hidden">
            <div className="grid divide-y border-b">
              <DateRangeField
                checkIn={checkIn}
                checkOut={checkOut}
                onChange={(ci, co) => updateUrl(ci, co, rooms)}
              />
              <GuestSelector rooms={rooms} onChange={(r) => updateUrl(checkIn, checkOut, r)} />
            </div>
            <CardContent className="grid gap-4 p-5">
              {!complete ? (
                <p className="text-muted-foreground flex items-start gap-2 text-sm">
                  <Info className="mt-0.5 size-4 shrink-0" />
                  {selections.filter(Boolean).length} of {rooms.length} room
                  {rooms.length === 1 ? '' : 's'} selected. Pick a price in the table to continue.
                </p>
              ) : quote.isPending ? (
                <Skeleton className="h-40" />
              ) : quote.error ? (
                <p className="text-destructive text-sm" role="alert">
                  {(quote.error as Error).message}
                </p>
              ) : quote.data ? (
                <QuoteSummary quote={quote.data} />
              ) : null}
              <Button size="lg" disabled={!complete || !quote.data} onClick={reserve}>
                Reserve
              </Button>
              <p className="text-muted-foreground flex items-center gap-1.5 text-xs">
                <ShieldCheck className="size-3.5" /> Instant confirmation once paid. You won’t be
                charged yet.
              </p>
            </CardContent>
          </Card>
        </aside>
      </div>

      <div className="bg-background/95 fixed inset-x-0 bottom-0 z-40 flex items-center justify-between gap-3 border-t px-4 py-3 backdrop-blur lg:hidden">
        <div>
          {quote.data ? (
            <>
              <div className="text-lg font-extrabold">{formatINR(quote.data.total)}</div>
              <div className="text-muted-foreground text-xs">total incl. taxes</div>
            </>
          ) : (
            <a href="#rooms" className="text-primary text-sm font-semibold">
              Choose a room
            </a>
          )}
        </div>
        <Button disabled={!quote.data} onClick={reserve}>
          Reserve
        </Button>
      </div>
    </div>
  )
}

export function QuoteSummary({ quote }: { quote: Quote }) {
  const couponOff = quote.discount - (quote.points_discount ?? 0) - (quote.deal?.amount ?? 0)
  return (
    <div className="grid gap-3 text-sm">
      {quote.rooms.map((r, i) => (
        <div key={i}>
          <div className="flex justify-between gap-2 font-semibold">
            <span className="truncate">{r.room_type_name}</span>
            <span className="tabular-nums">{formatINR(r.subtotal)}</span>
          </div>
          <div className="text-muted-foreground text-xs">
            {MEAL_LABEL[r.meal_plan]} · {r.floor_guaranteed ? r.floor_band_label : 'Any floor'} ·{' '}
            {r.nights.length} night{r.nights.length === 1 ? '' : 's'}
            {r.extra_beds ? ` · ${r.extra_beds} extra bed` : ''}
          </div>
        </div>
      ))}
      {quote.addons.map((a) => (
        <div key={a.addon_id} className="flex justify-between gap-2">
          <span className="text-muted-foreground truncate">
            {a.name}
            {a.quantity > 1 ? ` × ${a.quantity}` : ''}
          </span>
          <span className="tabular-nums">{formatINR(a.total)}</span>
        </div>
      ))}
      {quote.deal ? (
        <div className="text-success flex justify-between">
          <span>
            {quote.deal.name} · {quote.deal.discount_pct}% off
          </span>
          <span className="tabular-nums">−{formatINR(quote.deal.amount)}</span>
        </div>
      ) : null}
      {couponOff ? (
        <div className="text-success flex justify-between">
          <span>Coupon {quote.coupon_code}</span>
          <span className="tabular-nums">−{formatINR(couponOff)}</span>
        </div>
      ) : null}
      {quote.points_discount ? (
        <div className="text-success flex justify-between">
          <span>{quote.points_used} loyalty points</span>
          <span className="tabular-nums">−{formatINR(quote.points_discount)}</span>
        </div>
      ) : null}
      <div className="flex justify-between">
        <span className="text-muted-foreground">Taxes (GST)</span>
        <span className="tabular-nums">{formatINR(quote.tax)}</span>
      </div>
      <div className="flex justify-between border-t pt-3 text-base font-extrabold">
        <span>Total</span>
        <span className="tabular-nums">{formatINR(quote.total)}</span>
      </div>
      <p
        className={
          quote.cancellation.is_refundable
            ? 'text-success text-xs'
            : 'text-muted-foreground text-xs'
        }
      >
        {quote.cancellation.free_until
          ? `Free cancellation until ${new Date(quote.cancellation.free_until).toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' })}`
          : quote.cancellation.description}
      </p>
    </div>
  )
}
