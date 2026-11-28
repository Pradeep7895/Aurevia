import { useQuery } from '@tanstack/react-query'
import { CalendarCheck, Star } from 'lucide-react'
import { Link, useSearchParams } from 'react-router'

import { EmptyState, ErrorState, StatusBadge } from '@/components/states'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import type { BookingSummary } from '@/features/booking/types'
import { apiFetch } from '@/lib/api'
import { formatINR, shortDate } from '@/lib/format'
import { cn } from '@/lib/utils'

const TABS = [
  { key: 'upcoming', label: 'Upcoming' },
  { key: 'completed', label: 'Completed' },
  { key: 'cancelled', label: 'Cancelled' },
  { key: 'all', label: 'All' },
]

export function BookingRow({ b, href }: { b: BookingSummary; href: string }) {
  return (
    <article className="bg-card group relative grid gap-4 overflow-hidden rounded-2xl border p-3 transition-shadow hover:shadow-md sm:grid-cols-[140px_1fr_auto]">
      <div className="bg-muted aspect-[4/3] overflow-hidden rounded-xl sm:aspect-auto sm:h-full">
        {b.hotel_photo ? (
          <img src={b.hotel_photo} alt="" loading="lazy" className="size-full object-cover" />
        ) : null}
      </div>
      <div className="min-w-0 py-1">
        <div className="flex flex-wrap items-center gap-2">
          <StatusBadge status={b.status} />
          <span className="text-muted-foreground text-xs">{b.code}</span>
        </div>
        <h3 className="mt-1 truncate text-lg font-bold">
          <Link to={href} className="after:absolute after:inset-0">
            {b.hotel_name}
          </Link>
        </h3>
        <p className="text-muted-foreground text-sm">{b.hotel_city}</p>
        <p className="mt-1 text-sm">
          {shortDate(b.check_in)} → {shortDate(b.check_out)} · {b.nights} night
          {b.nights === 1 ? '' : 's'} · {b.rooms_count} room{b.rooms_count === 1 ? '' : 's'}
        </p>
      </div>
      <div className="flex flex-col items-end justify-between gap-2 py-1">
        <div className="text-right">
          <div className="font-extrabold">{formatINR(b.total)}</div>
          <div className="text-muted-foreground text-xs">
            {b.amount_paid ? `Paid ${formatINR(b.amount_paid)}` : 'Pay at hotel'}
          </div>
        </div>
        {b.can_review ? (
          <Button size="sm" variant="accent" asChild className="relative z-10">
            <Link to={`/bookings/${b.code}/review`}>
              <Star /> Write a review
            </Link>
          </Button>
        ) : null}
      </div>
    </article>
  )
}

export function MyBookingsPage() {
  const [params, setParams] = useSearchParams()
  const tab = params.get('tab') ?? 'upcoming'
  const { data, isPending, error, refetch } = useQuery({
    queryKey: ['my-bookings', tab],
    queryFn: () =>
      apiFetch<{ items: BookingSummary[]; total: number; counts: Record<string, number> }>(
        `/api/v1/bookings/me?tab=${tab}&page_size=50`,
      ),
  })

  return (
    <div className="mx-auto w-full max-w-6xl px-4 py-10 sm:px-6 lg:px-10">
      <h1 className="text-2xl font-bold tracking-tight">My bookings</h1>
      <div
        role="tablist"
        aria-label="Booking filters"
        className="mt-6 flex gap-1 overflow-x-auto border-b"
      >
        {TABS.map((t) => (
          <button
            key={t.key}
            role="tab"
            aria-selected={tab === t.key}
            onClick={() => setParams({ tab: t.key })}
            className={cn(
              '-mb-px border-b-2 px-4 py-2 text-sm font-semibold whitespace-nowrap',
              tab === t.key
                ? 'border-primary text-primary'
                : 'text-muted-foreground hover:text-foreground border-transparent',
            )}
          >
            {t.label}
            {data?.counts[t.key] ? (
              <span className="text-muted-foreground ml-1.5 text-xs">({data.counts[t.key]})</span>
            ) : null}
          </button>
        ))}
      </div>
      <div className="mt-6 grid gap-4">
        {error ? (
          <ErrorState error={error} onRetry={() => void refetch()} />
        ) : isPending ? (
          Array.from({ length: 3 }).map((_, i) => <Skeleton key={i} className="h-32 rounded-2xl" />)
        ) : data?.items.length ? (
          data.items.map((b) => <BookingRow key={b.code} b={b} href={`/bookings/${b.code}`} />)
        ) : (
          <EmptyState
            icon={CalendarCheck}
            title={tab === 'upcoming' ? 'No upcoming trips' : 'Nothing here yet'}
            description="When you book a stay it shows up here."
            action={
              <Button asChild>
                <Link to="/search">Find a hotel</Link>
              </Button>
            }
          />
        )}
      </div>
    </div>
  )
}
