import { motion } from 'framer-motion'
import {
  ArrowRight,
  ArrowUpRight,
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
import { EASE_OUT, Reveal } from '@/components/reveal'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { useFeatured } from '@/features/hotels/api'
import { buildSearchUrl, SearchBar } from '@/features/search/SearchBar'
import { BRAND } from '@/lib/brand'
import { formatINR } from '@/lib/format'
import { useLocationStore } from '@/stores/location'
import { useTripStore } from '@/stores/trip'

const photo = (id: string, w: number) =>
  `https://images.unsplash.com/photo-${id}?auto=format&fit=crop&w=${w}&q=75`

const HERO_PHOTO = '1542314831-068cd1dbfeeb'
const STORY_PHOTO = '1520250497591-112f2f40a3f4'

const DESTINATIONS = [
  {
    city: 'Goa',
    tagline: 'Beaches & shacks',
    lat: 15.5517,
    lng: 73.7565,
    photo: '1512343879784-a960bf40e7f2',
  },
  {
    city: 'Jaipur',
    tagline: 'Forts & havelis',
    lat: 26.9239,
    lng: 75.8267,
    photo: '1477587458883-47145ed94245',
  },
  {
    city: 'Mumbai',
    tagline: 'The city by the sea',
    lat: 18.9398,
    lng: 72.8355,
    photo: '1570168007204-dfb528c6958f',
  },
  {
    city: 'New Delhi',
    tagline: 'History & food',
    lat: 28.6315,
    lng: 77.2167,
    photo: '1587474260584-136574528ed5',
  },
  {
    city: 'Bengaluru',
    tagline: 'Gardens & cafés',
    lat: 12.9756,
    lng: 77.6066,
    photo: '1596176530529-78163a4f7af2',
  },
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

const TRUST = ['Verified-stay reviews', 'Instant confirmation', 'Floor-wise pricing']

// Hero copy enters in a short cascade; everything below reveals on scroll.
const heroItem = (i: number) => ({
  initial: { opacity: 0, y: 18 },
  animate: { opacity: 1, y: 0 },
  transition: { duration: 0.7, delay: 0.1 + i * 0.08, ease: EASE_OUT },
})

const SECTION = 'mx-auto w-full max-w-[2200px] px-4 sm:px-6 lg:px-10 2xl:px-14'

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
      {/* Hero */}
      <section className="relative isolate flex min-h-[88svh] items-end overflow-hidden">
        <img
          src={photo(HERO_PHOTO, 2200)}
          alt=""
          fetchPriority="high"
          className="aurevia-settle absolute inset-0 -z-10 size-full object-cover"
        />
        <div className="absolute inset-0 -z-10 bg-gradient-to-t from-[#09201D]/95 via-[#09201D]/60 to-[#09201D]/35" />
        <div className="absolute inset-x-0 bottom-0 -z-10 h-48 bg-gradient-to-t from-[var(--background)] to-transparent" />

        <div className={`${SECTION} pt-32 pb-16 sm:pb-20 lg:pb-24`}>
          <motion.p
            {...heroItem(0)}
            className="border-brand-gold-muted/40 text-brand-gold mb-5 inline-flex items-center gap-2 rounded-full border bg-[#09201D]/60 px-3.5 py-1 text-xs font-semibold tracking-[0.18em] uppercase backdrop-blur-sm"
          >
            {BRAND.products.stays.name}
          </motion.p>
          <motion.h1
            {...heroItem(1)}
            className="max-w-4xl font-[family-name:var(--font-display)] text-[clamp(2.5rem,5vw,5rem)] leading-[1.04] font-extrabold tracking-tight text-balance text-white"
          >
            Stays near you, <span className="text-brand-gold">booked in minutes.</span>
          </motion.h1>
          <motion.p
            {...heroItem(2)}
            className="mt-5 max-w-2xl text-[clamp(1rem,1.25vw,1.2rem)] text-pretty text-white/85"
          >
            {BRAND.products.stays.tagline} Compare rooms, floors and meal plans with verified
            reviews and instant confirmation.
          </motion.p>
          <motion.div {...heroItem(3)}>
            <SearchBar className="mt-9 w-full" />
          </motion.div>
          <motion.div {...heroItem(4)} className="mt-5 flex flex-wrap items-center gap-x-6 gap-y-3">
            <Button variant="secondary" onClick={nearMe} disabled={status === 'locating'}>
              <LocateFixed /> {status === 'locating' ? 'Finding you…' : 'Hotels near me'}
            </Button>
            <ul className="flex flex-wrap gap-x-5 gap-y-2 text-sm text-white/80">
              {TRUST.map((t) => (
                <li key={t} className="flex items-center gap-1.5">
                  <BadgeCheck className="text-brand-gold size-4" /> {t}
                </li>
              ))}
            </ul>
          </motion.div>
        </div>
      </section>

      {/* Top-rated */}
      <section className={`${SECTION} py-14`}>
        <Reveal className="mb-7 flex items-end justify-between gap-4">
          <div>
            <p className="text-brand-gold-muted text-xs font-semibold tracking-[0.18em] uppercase">
              Guest favourites
            </p>
            <h2 className="mt-1 text-3xl font-bold tracking-tight">Top-rated stays</h2>
            <p className="text-muted-foreground mt-1 text-sm">Ranked by verified guest reviews</p>
          </div>
          <Button variant="ghost" asChild className="hidden sm:inline-flex">
            <Link to="/search">
              Explore all <ArrowRight />
            </Link>
          </Button>
        </Reveal>
        <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-[repeat(auto-fill,minmax(285px,1fr))]">
          {isPending
            ? Array.from({ length: 4 }).map((_, i) => (
                <div key={i} className="bg-card overflow-hidden rounded-2xl border">
                  <Skeleton className="aspect-[4/3] w-full" />
                  <div className="grid gap-2 p-4">
                    <Skeleton className="h-5 w-3/4" />
                    <Skeleton className="h-4 w-1/2" />
                    <Skeleton className="mt-2 h-5 w-1/3" />
                  </div>
                </div>
              ))
            : featured?.map((h, i) => (
                <Reveal key={h.id} delay={Math.min(i, 5) * 0.06}>
                  <Link
                    to={`/hotels/${h.slug}`}
                    className="group bg-card block h-full overflow-hidden rounded-2xl border transition-[transform,box-shadow] duration-300 hover:-translate-y-1 hover:shadow-xl"
                  >
                    <div className="bg-muted aspect-[4/3] overflow-hidden">
                      {h.photos[0] ? (
                        <img
                          src={h.photos[0]}
                          alt=""
                          loading="lazy"
                          className="size-full object-cover transition-transform duration-700 group-hover:scale-105"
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
                </Reveal>
              ))}
        </div>
      </section>

      {/* Destinations */}
      <section className={`${SECTION} pb-16`}>
        <Reveal className="mb-7">
          <p className="text-brand-gold-muted text-xs font-semibold tracking-[0.18em] uppercase">
            Where to next
          </p>
          <h2 className="mt-1 text-3xl font-bold tracking-tight">Popular destinations</h2>
        </Reveal>
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 md:grid-cols-5">
          {DESTINATIONS.map((d, i) => (
            <Reveal key={d.city} delay={i * 0.06}>
              <button
                type="button"
                onClick={() => goCity(d)}
                className="group focus-visible:ring-ring/50 relative block aspect-[3/4] max-h-96 w-full overflow-hidden rounded-2xl text-left focus-visible:ring-[3px] focus-visible:outline-none"
              >
                <img
                  src={photo(d.photo, 700)}
                  alt=""
                  loading="lazy"
                  className="absolute inset-0 size-full object-cover transition-transform duration-700 group-hover:scale-110"
                />
                <div className="absolute inset-0 bg-gradient-to-t from-[#09201D]/90 via-[#09201D]/20 to-transparent" />
                <div className="absolute inset-x-0 bottom-0 flex items-end justify-between p-4 text-white">
                  <div>
                    <div className="text-lg font-bold">{d.city}</div>
                    <div className="text-xs text-white/80">{d.tagline}</div>
                  </div>
                  <ArrowUpRight className="text-brand-gold size-5 translate-y-1 opacity-0 transition-all duration-300 group-hover:translate-y-0 group-hover:opacity-100" />
                </div>
              </button>
            </Reveal>
          ))}
        </div>
      </section>

      {/* Why Aurevia */}
      <section className="bg-muted/40 border-y">
        <div
          className={`${SECTION} grid items-center gap-10 py-16 lg:grid-cols-[1fr_1.1fr] lg:gap-16`}
        >
          <Reveal className="relative">
            <img
              src={photo(STORY_PHOTO, 1400)}
              alt="Resort pool among palm trees"
              loading="lazy"
              className="aspect-[4/3] w-full rounded-3xl object-cover shadow-xl"
            />
            <div className="border-brand-gold-muted/40 absolute -bottom-5 left-5 rounded-2xl border bg-[#09201D] px-5 py-3 text-white shadow-lg">
              <p className="text-brand-gold text-xs tracking-[0.16em] uppercase">{BRAND.name}</p>
              <p className="text-sm font-semibold">{BRAND.tagline}</p>
            </div>
          </Reveal>
          <div>
            <Reveal>
              <p className="text-brand-gold-muted text-xs font-semibold tracking-[0.18em] uppercase">
                Why {BRAND.name}
              </p>
              <h2 className="mt-1 text-3xl font-bold tracking-tight">
                Booking that tells you everything upfront
              </h2>
            </Reveal>
            <div className="mt-8 grid gap-6 sm:grid-cols-2">
              {FEATURES.map(({ icon: Icon, title, text }, i) => (
                <Reveal key={title} delay={i * 0.08}>
                  <div className="bg-primary/10 text-primary dark:text-brand-gold inline-flex rounded-xl p-2.5">
                    <Icon className="size-5" />
                  </div>
                  <h3 className="mt-3 font-semibold">{title}</h3>
                  <p className="text-muted-foreground mt-1 text-sm">{text}</p>
                </Reveal>
              ))}
            </div>
          </div>
        </div>
      </section>

      {/* Partner CTA */}
      <section className={`${SECTION} py-16`}>
        <Reveal>
          <div className="relative isolate flex flex-col items-start justify-between gap-6 overflow-hidden rounded-3xl bg-gradient-to-br from-[#09201D] to-[#173E37] p-8 text-white sm:flex-row sm:items-center sm:p-12">
            <div className="bg-brand-gold/20 absolute -top-24 -right-16 -z-10 size-72 rounded-full blur-3xl" />
            <div className="flex items-start gap-4">
              <Building2 className="text-brand-gold size-10 shrink-0" />
              <div>
                <h2 className="text-2xl font-bold tracking-tight">Own a hotel?</h2>
                <p className="mt-1 max-w-xl text-white/80">
                  List your property, manage rooms and rates, and get instantly confirmed bookings
                  with {BRAND.products.partner.name}.
                </p>
              </div>
            </div>
            <Button
              size="lg"
              asChild
              className="bg-brand-gold hover:bg-brand-gold/90 text-[#09201D]"
            >
              <Link to="/signup?role=hotel">
                List your property <ArrowRight />
              </Link>
            </Button>
          </div>
        </Reveal>
      </section>
    </>
  )
}
