import {
  ArrowRight,
  BadgeCheck,
  Building2,
  Layers,
  LocateFixed,
  MessageSquare,
  ShieldCheck,
} from 'lucide-react'
import { Link, useNavigate } from 'react-router'
import { toast } from 'sonner'

import { RatingPill } from '@/components/rating'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { useFeatured } from '@/features/hotels/api'
import { buildSearchUrl, SearchBar } from '@/features/search/SearchBar'
import { BRAND } from '@/lib/brand'
import { formatINR } from '@/lib/format'
import { useLocationStore } from '@/stores/location'
import { useTripStore } from '@/stores/trip'

const DESTINATIONS = [
  { city: 'Goa', tagline: 'Beaches & shacks', lat: 15.5517, lng: 73.7565 },
  { city: 'Jaipur', tagline: 'Forts & havelis', lat: 26.9239, lng: 75.8267 },
  { city: 'Mumbai', tagline: 'The city by the sea', lat: 18.9398, lng: 72.8355 },
  { city: 'New Delhi', tagline: 'History & food', lat: 28.6315, lng: 77.2167 },
  { city: 'Bengaluru', tagline: 'Gardens & cafés', lat: 12.9756, lng: 77.6066 },
]

const FEATURES = [
  {
    icon: Layers,
    title: 'Pick your floor',
    text: 'See prices by floor band and choose a guaranteed high floor or the best deal.',
  },
  {
    icon: BadgeCheck,
    title: 'Instant confirmation',
    text: 'Pay securely with UPI, cards or netbanking and get your voucher in seconds.',
  },
  {
    icon: ShieldCheck,
    title: 'Verified reviews',
    text: 'Only guests who completed a stay can review, so ratings mean something.',
  },
  {
    icon: MessageSquare,
    title: 'Book by chatting',
    text: 'Ask the assistant for “a couple-friendly hotel near Baga under ₹5,000”.',
  },
]

export function HomePage() {
  const navigate = useNavigate()
  const { data: featured, isPending } = useFeatured()
  const { request, status } = useLocationStore()
  const setDestination = useTripStore((s) => s.setDestination)

  const nearMe = async () => {
    const coords = await request()
    if (!coords) {
      toast.error(useLocationStore.getState().error ?? 'Location unavailable')
      return
    }
    setDestination({ label: 'Near me', lat: coords.lat, lng: coords.lng, nearMe: true })
    navigate(buildSearchUrl())
  }

  const goCity = (d: (typeof DESTINATIONS)[number]) => {
    setDestination({ label: d.city, lat: d.lat, lng: d.lng })
    navigate(buildSearchUrl())
  }

  return (
    <>
      <section className="relative isolate overflow-hidden">
        <img
          src="https://picsum.photos/seed/hms-hero-coast/2000/1100"
          alt=""
          className="absolute inset-0 -z-10 size-full object-cover"
        />
        <div className="absolute inset-0 -z-10 bg-gradient-to-b from-slate-950/70 via-slate-950/50 to-[var(--background)]" />
        <div className="mx-auto w-full max-w-[2200px] px-4 pt-16 pb-14 sm:px-6 sm:pt-20 sm:pb-16 lg:px-10 lg:pt-28 2xl:px-14">
          <div className="mb-4 inline-flex items-center gap-2 rounded-full border border-brand-gold-muted/35 bg-[#09201D]/70 px-3.5 py-1 text-xs font-semibold tracking-[0.16em] uppercase text-brand-gold backdrop-blur-xs">
            <span>{BRAND.products.stays.name}</span>
          </div>
          <h1 className="max-w-3xl text-[clamp(2.25rem,4vw,4.25rem)] leading-[1.08] font-extrabold tracking-tight text-balance text-white">
            Stays near you, booked in minutes.
          </h1>
          <p className="mt-4 max-w-2xl text-[clamp(1rem,1.25vw,1.25rem)] text-pretty text-white/85">
            {BRAND.products.stays.tagline} Compare rooms, floors and meal plans with verified
            reviews and instant confirmation.
          </p>
          <SearchBar className="mt-8 w-full" />
          <div className="mt-4 flex flex-wrap items-center gap-3">
            <Button variant="secondary" onClick={nearMe} disabled={status === 'locating'}>
              <LocateFixed /> {status === 'locating' ? 'Finding you…' : 'Hotels near me'}
            </Button>
            <span className="text-sm text-white/80">
              or try {BRAND.products.intelligence.name} in the corner
            </span>
          </div>
        </div>
      </section>

      <section className="mx-auto w-full max-w-[2200px] px-4 py-12 sm:px-6 lg:px-10 2xl:px-14">
        <div className="mb-6 flex items-end justify-between">
          <div>
            <h2 className="text-2xl font-bold tracking-tight">Top-rated stays</h2>
            <p className="text-muted-foreground text-sm">Ranked by verified guest reviews</p>
          </div>
        </div>
        <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-[repeat(auto-fill,minmax(285px,1fr))]">
          {isPending
            ? Array.from({ length: 4 }).map((_, i) => (
                <div key={i} className="bg-card overflow-hidden rounded-2xl border">
                  <Skeleton className="aspect-[4/3] w-full" />
                  <div className="grid gap-2 p-4">
                    <Skeleton className="h-5 w-3/4" />
                    <Skeleton className="h-4 w-1/2" />
                    <Skeleton className="h-5 w-1/3 mt-2" />
                  </div>
                </div>
              ))
            : featured?.map((h) => (
                <Link
                  key={h.id}
                  to={`/hotels/${h.slug}`}
                  className="group bg-card overflow-hidden rounded-2xl border transition-shadow hover:shadow-lg"
                >
                  <div className="bg-muted aspect-[4/3] overflow-hidden">
                    {h.photos[0] ? (
                      <img
                        src={h.photos[0]}
                        alt=""
                        loading="lazy"
                        className="size-full object-cover transition-transform duration-500 group-hover:scale-105"
                      />
                    ) : null}
                  </div>
                  <div className="grid gap-2 p-4">
                    <div>
                      <h3 className="truncate font-bold">{h.name}</h3>
                      <p className="text-muted-foreground text-sm">{h.city}</p>
                    </div>
                    <RatingPill rating={h.rating_avg} count={h.rating_count} size="sm" />
                    {h.from_price ? (
                      <p className="text-sm">
                        From <span className="font-bold">{formatINR(h.from_price)}</span>
                        <span className="text-muted-foreground"> / night</span>
                      </p>
                    ) : null}
                  </div>
                </Link>
              ))}
        </div>
      </section>

      <section className="mx-auto w-full max-w-[2200px] px-4 pb-12 sm:px-6 lg:px-10 2xl:px-14">
        <h2 className="mb-6 text-2xl font-bold tracking-tight">Popular destinations</h2>
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 md:grid-cols-5">
          {DESTINATIONS.map((d) => (
            <button
              key={d.city}
              type="button"
              onClick={() => goCity(d)}
              className="group relative aspect-[3/4] max-h-96 w-full overflow-hidden rounded-2xl text-left"
            >
              <img
                src={`https://picsum.photos/seed/hms-city-${d.city.toLowerCase().replace(' ', '-')}/600/800`}
                alt=""
                loading="lazy"
                className="absolute inset-0 size-full object-cover transition-transform duration-500 group-hover:scale-105"
              />
              <div className="absolute inset-0 bg-gradient-to-t from-slate-950/80 to-transparent" />
              <div className="absolute bottom-0 p-4 text-white">
                <div className="text-lg font-bold">{d.city}</div>
                <div className="text-xs text-white/80">{d.tagline}</div>
              </div>
            </button>
          ))}
        </div>
      </section>

      <section className="bg-muted/40 border-y">
        <div className="mx-auto grid w-full max-w-[2200px] gap-6 px-4 py-14 sm:grid-cols-2 sm:px-6 lg:grid-cols-4 lg:px-10 2xl:px-14">
          {FEATURES.map(({ icon: Icon, title, text }) => (
            <div key={title}>
              <div className="bg-primary/10 text-primary inline-flex rounded-xl p-2.5">
                <Icon className="size-5" />
              </div>
              <h3 className="mt-3 font-semibold">{title}</h3>
              <p className="text-muted-foreground mt-1 text-sm">{text}</p>
            </div>
          ))}
        </div>
      </section>

      <section className="mx-auto w-full max-w-[2200px] px-4 py-14 sm:px-6 lg:px-10 2xl:px-14">
        <div className="bg-primary text-primary-foreground flex flex-col items-start justify-between gap-6 rounded-3xl p-8 sm:flex-row sm:items-center sm:p-10">
          <div className="flex items-start gap-4">
            <Building2 className="size-10 shrink-0 opacity-80" />
            <div>
              <h2 className="text-2xl font-bold tracking-tight">Own a hotel?</h2>
              <p className="mt-1 opacity-85">
                List your property, manage rooms and rates, and get instantly confirmed bookings.
              </p>
            </div>
          </div>
          <Button variant="secondary" size="lg" asChild>
            <Link to="/signup?role=hotel">
              List your property <ArrowRight />
            </Link>
          </Button>
        </div>
      </section>
    </>
  )
}
