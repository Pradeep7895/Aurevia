import { ArrowRight, LocateFixed } from 'lucide-react'
import { Link, useNavigate } from 'react-router'
import { toast } from 'sonner'

import { RatingPill } from '@/components/rating'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { useFeatured } from '@/features/hotels/api'
import { buildSearchUrl, SearchBar } from '@/features/search/SearchBar'
import { formatINR } from '@/lib/format'
import { useLocationStore } from '@/stores/location'
import { useTripStore } from '@/stores/trip'

const photo = (id: string, w: number) =>
  `https://images.unsplash.com/photo-${id}?auto=format&fit=crop&w=${w}&q=75`

// None of these are used as a seeded hotel's own photo, so no picture shows twice on the page.
const HERO_PHOTO = '1501117716987-c8c394bb29df'
const ROOM_PHOTO = '1496417263034-38ec4f0b665a'
const PARTNER_PHOTO = '1590381105924-c72589b9ef3f'

const CITIES = [
  { city: 'Goa', lat: 15.5517, lng: 73.7565, photo: '1512343879784-a960bf40e7f2' },
  {
    city: 'Jaipur',
    lat: 26.9239,
    lng: 75.8267,
    photo: '1477587458883-47145ed94245',
  },
  {
    city: 'Mumbai',
    lat: 18.9398,
    lng: 72.8355,
    photo: '1570168007204-dfb528c6958f',
  },
  {
    city: 'New Delhi',
    lat: 28.6315,
    lng: 77.2167,
    photo: '1587474260584-136574528ed5',
  },
  {
    city: 'Bengaluru',
    lat: 12.9756,
    lng: 77.6066,
    photo: '1596176530529-78163a4f7af2',
  },
]

const DETAILS = [
  {
    title: 'Choose your floor',
    text: 'Rooms are priced by floor band, so a high floor is something you book, not something you ask for at check-in.',
  },
  {
    title: 'Add a meal plan',
    text: 'Room only, breakfast, or breakfast and one meal, with the difference shown per night.',
  },
  {
    title: 'Pay and get confirmed',
    text: 'Pay by UPI, card or netbanking. If the room is free, the booking confirms the moment payment clears.',
  },
  {
    title: 'Read reviews from real stays',
    text: 'Only guests who checked out can leave a review, and hotels can reply in public.',
  },
]

// Each landing section fills one screen on desktop; content sits at the top, never centred.
const SECTION = 'mx-auto w-full max-w-[1320px] px-4 sm:px-8 lg:px-12'
const SCREEN = 'lg:min-h-[calc(100svh-4rem)] py-20 lg:py-28'

export function HomePage() {
  const navigate = useNavigate()
  const { data: featured, isPending } = useFeatured()
  const { request, status } = useLocationStore()
  const setDestination = useTripStore((s) => s.setDestination)

  const prices = featured?.map((h) => h.from_price).filter((p): p is number => !!p) ?? []
  const lowest = prices.length ? Math.min(...prices) : null

  const nearMe = async () => {
    const coords = await request()
    if (!coords) {
      toast.error(useLocationStore.getState().error ?? 'Location unavailable')
      return
    }
    setDestination({ label: 'Near me', lat: coords.lat, lng: coords.lng, nearMe: true })
    navigate(buildSearchUrl())
  }

  const goCity = (c: (typeof CITIES)[number]) => {
    setDestination({ label: c.city, lat: c.lat, lng: c.lng })
    navigate(buildSearchUrl())
  }

  return (
    <>
      {/* Hero: one photograph, one flat scrim, the search as the main action */}
      <section className="relative isolate flex min-h-[calc(100svh-4rem)] items-end overflow-hidden bg-[#09201D]">
        <img
          src={photo(HERO_PHOTO, 2400)}
          alt="Hotel room with an open window onto the sea"
          fetchPriority="high"
          className="absolute inset-0 -z-10 size-full object-cover"
        />
        <div className="absolute inset-0 -z-10 bg-[#09201D]/40" />

        <div className={`${SECTION} pt-24 pb-14 lg:pb-20`}>
          <h1 className="max-w-5xl font-[family-name:var(--font-display)] text-[clamp(2.5rem,5.4vw,5.25rem)] leading-[1.02] font-normal tracking-[-0.025em] text-balance text-white">
            Hotels in Goa, Jaipur, Mumbai, Delhi and Bengaluru
          </h1>
          <p className="mt-6 max-w-2xl text-[clamp(1rem,1.2vw,1.2rem)] leading-relaxed text-pretty text-white/85">
            Compare rooms by floor and meal plan, see the full price before you pay, and get a
            confirmed booking as soon as payment clears.
          </p>

          <SearchBar className="mt-10 w-full" />

          <div className="mt-5 flex flex-wrap items-center gap-x-6 gap-y-3 text-white">
            <Button variant="secondary" onClick={nearMe} disabled={status === 'locating'}>
              <LocateFixed /> {status === 'locating' ? 'Finding you…' : 'Find hotels near me'}
            </Button>
            {lowest ? (
              <p className="text-sm text-white/85">
                Rooms from <span className="font-semibold text-white">{formatINR(lowest)}</span> a
                night
              </p>
            ) : null}
          </div>
        </div>
      </section>

      {/* Cities: one large tile and four small ones */}
      <section className={`${SECTION} ${SCREEN}`}>
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <h2 className="font-[family-name:var(--font-display)] text-4xl font-normal tracking-tight lg:text-5xl">
              Hotels by city
            </h2>
            <p className="text-muted-foreground mt-3 max-w-xl">
              Pick a city to see its hotels on a map, with prices for your dates.
            </p>
          </div>
        </div>
        <div className="mt-10 grid gap-4 sm:grid-cols-2 lg:h-[calc(100svh-22rem)] lg:min-h-[480px] lg:grid-cols-4 lg:grid-rows-2">
          {CITIES.map((c, i) => (
            <button
              key={c.city}
              type="button"
              onClick={() => goCity(c)}
              className={`group bg-card hover:border-foreground/25 focus-visible:ring-ring/60 flex flex-col overflow-hidden rounded-xl border text-left transition-[transform,border-color,box-shadow] duration-200 hover:shadow-[0_12px_24px_rgba(9,32,29,0.08)] focus-visible:ring-2 focus-visible:outline-none motion-safe:hover:-translate-y-0.5 ${
                i === 0 ? 'sm:col-span-2 lg:row-span-2' : ''
              }`}
            >
              <div className="bg-muted relative aspect-[4/3] overflow-hidden sm:aspect-auto sm:min-h-44 sm:flex-1">
                <img
                  src={photo(c.photo, i === 0 ? 1400 : 800)}
                  alt=""
                  loading="lazy"
                  className="absolute inset-0 size-full object-cover transition-transform duration-[600ms] ease-out group-hover:scale-[1.03]"
                />
              </div>
              <div className="flex items-center justify-between gap-3 px-4 py-3.5">
                <span className="font-semibold">{c.city}</span>
                <ArrowRight className="text-muted-foreground group-hover:text-foreground size-4 transition-[transform,color] duration-150 group-hover:translate-x-[3px]" />
              </div>
            </button>
          ))}
        </div>
      </section>

      {/* Highest-rated hotels */}
      <section className="bg-secondary/50 border-y">
        <div className={`${SECTION} ${SCREEN}`}>
          <div className="flex flex-wrap items-end justify-between gap-4">
            <div>
              <h2 className="font-[family-name:var(--font-display)] text-4xl font-normal tracking-tight lg:text-5xl">
                Highest-rated hotels
              </h2>
              <p className="text-muted-foreground mt-3 max-w-xl">
                Ranked by reviews from guests who completed a stay.
              </p>
            </div>
            <Link
              to="/search"
              className="group text-foreground inline-flex items-center gap-1.5 text-sm font-semibold underline decoration-current/30 underline-offset-[6px] transition-colors hover:decoration-current"
            >
              See all hotels
              <ArrowRight className="size-4 transition-transform duration-150 group-hover:translate-x-[3px]" />
            </Link>
          </div>
          <div className="mt-10 grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-4">
            {isPending
              ? Array.from({ length: 4 }).map((_, i) => (
                  <div key={i} className="bg-card overflow-hidden rounded-xl border">
                    <Skeleton className="aspect-[4/5] w-full rounded-none" />
                    <div className="grid gap-2 p-4">
                      <Skeleton className="h-5 w-3/4" />
                      <Skeleton className="h-4 w-1/2" />
                    </div>
                  </div>
                ))
              : featured?.slice(0, 4).map((h) => (
                  <Link
                    key={h.id}
                    to={`/hotels/${h.slug}`}
                    className="group bg-card hover:border-foreground/25 flex flex-col overflow-hidden rounded-xl border transition-[transform,border-color,box-shadow] duration-200 hover:shadow-[0_12px_24px_rgba(9,32,29,0.08)] motion-safe:hover:-translate-y-0.5"
                  >
                    <div className="bg-muted aspect-[4/5] overflow-hidden">
                      {h.photos[0] ? (
                        <img
                          src={h.photos[0]}
                          alt=""
                          loading="lazy"
                          className="size-full object-cover transition-transform duration-[600ms] ease-out group-hover:scale-[1.03]"
                        />
                      ) : null}
                    </div>
                    <div className="flex flex-1 flex-col gap-3 p-4">
                      <div className="min-w-0">
                        <h3 className="truncate font-semibold">{h.name}</h3>
                        <p className="text-muted-foreground text-sm">{h.city}</p>
                      </div>
                      <RatingPill rating={h.rating_avg} count={h.rating_count} size="sm" />
                      {h.from_price ? (
                        <p className="mt-auto text-sm">
                          From <span className="font-semibold">{formatINR(h.from_price)}</span>
                          <span className="text-muted-foreground"> a night</span>
                        </p>
                      ) : null}
                    </div>
                  </Link>
                ))}
          </div>
        </div>
      </section>

      {/* What is shown before paying: numbered rows beside one room photograph */}
      <section className={`${SECTION} ${SCREEN} grid items-start gap-12 lg:grid-cols-2 lg:gap-20`}>
        <div>
          <h2 className="font-[family-name:var(--font-display)] text-4xl font-normal tracking-tight lg:text-5xl">
            Floors, meal plans and the full price upfront
          </h2>
          <ol className="mt-10 divide-y border-y">
            {DETAILS.map((d, i) => (
              <li key={d.title} className="grid grid-cols-[2.5rem_1fr] gap-x-4 py-6">
                <span className="text-brand-gold-muted font-[family-name:var(--font-display)] text-xl tabular-nums">
                  {String(i + 1).padStart(2, '0')}
                </span>
                <div>
                  <h3 className="font-semibold">{d.title}</h3>
                  <p className="text-muted-foreground mt-1.5 leading-relaxed">{d.text}</p>
                </div>
              </li>
            ))}
          </ol>
        </div>
        <img
          src={photo(ROOM_PHOTO, 1400)}
          alt="Made bed beside a brass lamp against a dark teal wall"
          loading="lazy"
          className="aspect-[4/5] w-full rounded-xl object-cover lg:aspect-auto lg:h-full lg:max-h-[calc(100svh-11rem)]"
        />
      </section>

      {/* For hotel owners */}
      <section className="dark:bg-card bg-[#09201D] text-[#F0E8D7]">
        <div className={`${SECTION} ${SCREEN} grid items-start gap-12 lg:grid-cols-2 lg:gap-20`}>
          <div className="lg:pt-4">
            <h2 className="font-[family-name:var(--font-display)] text-4xl font-normal tracking-tight lg:text-5xl">
              List your hotel on Aurevia
            </h2>
            <p className="mt-5 max-w-lg text-lg leading-relaxed text-[#F0E8D7]/80">
              Set up room types, floor-wise rates and availability, and receive bookings that
              confirm without a phone call. Earnings and guest reviews sit in the same dashboard.
            </p>
            <Button
              size="lg"
              asChild
              className="bg-brand-gold hover:bg-brand-gold/85 mt-9 text-[#09201D]"
            >
              <Link to="/signup?role=hotel">
                List your property <ArrowRight />
              </Link>
            </Button>
          </div>
          <img
            src={photo(PARTNER_PHOTO, 1400)}
            alt="Wood-panelled hotel lobby with a sofa between two lamps"
            loading="lazy"
            className="aspect-[4/5] w-full rounded-xl object-cover lg:aspect-auto lg:h-full lg:max-h-[calc(100svh-11rem)]"
          />
        </div>
      </section>
    </>
  )
}
