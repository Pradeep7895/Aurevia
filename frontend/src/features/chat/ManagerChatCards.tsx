import { BedDouble, CalendarCheck, IndianRupee, Mail, Phone, Star, Wrench } from 'lucide-react'
import { Link } from 'react-router'

import { StatusBadge } from '@/components/states'
import { Badge } from '@/components/ui/badge'
import { formatINR, shortDate } from '@/lib/format'

interface TodaySummaryItem {
  code: string
  guest_name?: string | null
  check_in: string
  check_out: string
  status: string
  rooms_count: number
}

interface ManagerTodayData {
  date: string
  hotel_name: string
  hotel_status: string
  stats: {
    occupancy_pct: number
    occupied_tonight: number
    total_rooms: number
    tonight_revenue: number
    arrivals: number
    departures: number
    in_house: number
    dirty_rooms: number
    maintenance_rooms: number
    unassigned_arrivals: number
    recent_bookings: number
  }
  arrivals: TodaySummaryItem[]
  departures: TodaySummaryItem[]
}

interface ManagerBookingItem {
  code: string
  status: string
  guest_name?: string | null
  guest_phone?: string | null
  guest_email?: string | null
  check_in: string
  check_out: string
  rooms_count: number
  assigned_rooms: string[]
  total: number
  balance_due: number
}

interface ManagerBookingDetailData {
  code: string
  status: string
  check_in: string
  check_out: string
  nights: number
  guest_name: string
  guest_email?: string | null
  guest_phone?: string | null
  special_requests?: string | null
  total: number
  amount_paid: number
  extra_charges: number
  balance_due: number
  rooms: Array<{
    id: string
    room_type_name?: string | null
    rate_plan_name?: string | null
    meal_plan?: string | null
    room_number?: string | null
    floor?: number | null
    adults: number
  }>
}

interface ManagerRoomItem {
  id: string
  room_number: string
  floor: number
  room_type: string
  status: string
  housekeeping_status: string
  occupied_by?: string | null
  booking_code?: string | null
}

interface ManagerRoomsData {
  counts: {
    total: number
    active: number
    maintenance: number
    blocked: number
    dirty: number
    clean: number
    inspected: number
    out_of_order: number
  }
  rooms: ManagerRoomItem[]
  total_matching: number
}

interface ManagerEarningsData {
  start: string
  end: string
  totals: {
    gross: number
    commission: number
    net: number
    bookings: number
    room_nights_sold: number
    adr: number
    occupancy_pct: number
    revpar: number
  }
}

interface ManagerReviewItem {
  id: string
  overall: number
  title: string
  body: string
  traveller_type?: string | null
  has_reply: boolean
  created_at: string
}

interface ManagerReviewsData {
  rating_avg: number
  rating_count: number
  items: ManagerReviewItem[]
}

export function ManagerTodayCard({ data }: { data: ManagerTodayData }) {
  const s = data.stats
  return (
    <div className="bg-card grid gap-2.5 rounded-xl border p-3 text-sm">
      <div className="flex items-center justify-between gap-2">
        <div className="min-w-0">
          <div className="truncate font-semibold">{data.hotel_name}</div>
          <div className="text-muted-foreground text-xs">Today · {shortDate(data.date)}</div>
        </div>
        <StatusBadge status={data.hotel_status} />
      </div>
      <div className="grid grid-cols-2 gap-1.5 text-xs">
        <div className="bg-muted/50 rounded-lg px-2.5 py-2">
          <div className="text-muted-foreground">Occupancy</div>
          <div className="font-semibold">
            {s.occupancy_pct}% ({s.occupied_tonight}/{s.total_rooms})
          </div>
        </div>
        <div className="bg-muted/50 rounded-lg px-2.5 py-2">
          <div className="text-muted-foreground">Tonight revenue</div>
          <div className="font-semibold">{formatINR(s.tonight_revenue)}</div>
        </div>
        <div className="bg-muted/50 rounded-lg px-2.5 py-2">
          <div className="text-muted-foreground">Front desk</div>
          <div className="font-semibold">
            {s.arrivals} in · {s.departures} out · {s.in_house} stayed
          </div>
        </div>
        <div className="bg-muted/50 rounded-lg px-2.5 py-2">
          <div className="text-muted-foreground">Rooms attention</div>
          <div className="font-semibold">
            {s.dirty_rooms} dirty · {s.maintenance_rooms} maint
          </div>
        </div>
      </div>
      {data.arrivals.length ? (
        <div className="grid gap-1 border-t pt-2">
          <div className="text-muted-foreground text-xs font-medium">Today&apos;s arrivals</div>
          {data.arrivals.slice(0, 3).map((b) => (
            <Link
              key={b.code}
              to={`/hotel/bookings/${b.code}`}
              className="hover:bg-muted flex items-center justify-between gap-2 rounded-lg px-2 py-1 text-xs"
            >
              <span className="truncate font-medium">
                {b.guest_name ?? 'Guest'} · {b.code}
              </span>
              <span className="text-muted-foreground shrink-0">
                {b.rooms_count} rm
              </span>
            </Link>
          ))}
        </div>
      ) : null}
      <div className="flex items-center justify-between border-t pt-2 text-xs">
        <span className="text-muted-foreground">
          {s.unassigned_arrivals} unassigned · {s.recent_bookings} new (24h)
        </span>
        <Link to="/hotel" className="text-primary font-semibold hover:underline">
          Open Today desk →
        </Link>
      </div>
    </div>
  )
}

export function ManagerBookingsCard({
  data,
}: {
  data: { scope: string; items: ManagerBookingItem[] }
}) {
  if (!data.items.length) {
    return (
      <div className="bg-card text-muted-foreground rounded-xl border p-3 text-xs">
        No matching bookings found.{' '}
        <Link to="/hotel/bookings" className="text-primary font-semibold hover:underline">
          View all bookings
        </Link>
      </div>
    )
  }
  return (
    <div className="grid gap-2">
      {data.items.slice(0, 6).map((b) => (
        <Link
          key={b.code}
          to={`/hotel/bookings/${b.code}`}
          className="bg-card hover:border-primary flex items-center justify-between gap-2 rounded-xl border p-3 text-sm transition-colors"
        >
          <div className="min-w-0">
            <div className="truncate font-semibold">{b.guest_name ?? 'Guest'}</div>
            <div className="text-muted-foreground text-xs">
              {b.code} · {shortDate(b.check_in)} → {shortDate(b.check_out)}
              {b.assigned_rooms.length
                ? ` · Rm ${b.assigned_rooms.join(', ')}`
                : ' · Unassigned'}
            </div>
            {b.balance_due > 0 ? (
              <div className="text-xs font-medium text-amber-600 dark:text-amber-400">
                Due {formatINR(b.balance_due)}
              </div>
            ) : null}
          </div>
          <StatusBadge status={b.status} />
        </Link>
      ))}
    </div>
  )
}

export function ManagerBookingDetailCard({ data }: { data: ManagerBookingDetailData }) {
  return (
    <div className="bg-card grid gap-2.5 rounded-xl border p-3 text-sm">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="truncate font-semibold">{data.guest_name}</div>
          <div className="text-muted-foreground text-xs">
            {data.code} · {shortDate(data.check_in)} → {shortDate(data.check_out)} ({data.nights}n)
          </div>
        </div>
        <StatusBadge status={data.status} />
      </div>
      <div className="text-muted-foreground flex flex-wrap gap-x-3 gap-y-1 text-xs">
        {data.guest_phone ? (
          <span className="inline-flex items-center gap-1">
            <Phone className="size-3" /> {data.guest_phone}
          </span>
        ) : null}
        {data.guest_email ? (
          <span className="inline-flex items-center gap-1">
            <Mail className="size-3" /> {data.guest_email}
          </span>
        ) : null}
      </div>
      <div className="grid gap-1 border-t pt-2 text-xs">
        {data.rooms.map((r) => (
          <div key={r.id} className="flex items-center justify-between gap-2">
            <span className="truncate">
              {r.room_type_name ?? 'Room'} {r.meal_plan ? `(${r.meal_plan})` : ''}
            </span>
            <Badge variant="outline" className="shrink-0 text-[11px]">
              {r.room_number ? `Room ${r.room_number}` : 'Unassigned'}
            </Badge>
          </div>
        ))}
      </div>
      {data.special_requests ? (
        <div className="bg-muted/50 rounded-lg px-2.5 py-1.5 text-xs">
          <span className="text-muted-foreground font-medium">Request: </span>
          {data.special_requests}
        </div>
      ) : null}
      <div className="flex items-center justify-between border-t pt-2 text-xs">
        <span>
          Total <strong>{formatINR(data.total)}</strong> · Paid{' '}
          <strong>{formatINR(data.amount_paid)}</strong>
          {data.balance_due > 0 ? ` · Due ${formatINR(data.balance_due)}` : ''}
        </span>
        <Link to={`/hotel/bookings/${data.code}`} className="text-primary font-semibold hover:underline">
          Open desk →
        </Link>
      </div>
    </div>
  )
}

export function ManagerRoomsCard({ data }: { data: ManagerRoomsData }) {
  const c = data.counts
  return (
    <div className="bg-card grid gap-2.5 rounded-xl border p-3 text-sm">
      <div className="flex flex-wrap gap-1.5 text-xs">
        <Badge variant="outline">
          <BedDouble className="mr-1 size-3" /> {c.total} total
        </Badge>
        <Badge variant="outline">{c.dirty} dirty</Badge>
        <Badge variant="outline">
          <Wrench className="mr-1 size-3" /> {c.maintenance} maintenance
        </Badge>
        {c.out_of_order > 0 ? <Badge variant="outline">{c.out_of_order} out of order</Badge> : null}
        {c.blocked > 0 ? <Badge variant="outline">{c.blocked} blocked</Badge> : null}
      </div>
      {data.rooms.length ? (
        <div className="grid max-h-56 gap-1 overflow-y-auto pr-1">
          {data.rooms.slice(0, 15).map((r) => (
            <div
              key={r.id}
              className="bg-muted/40 flex items-center justify-between gap-2 rounded-lg px-2.5 py-1.5 text-xs"
            >
              <div className="min-w-0">
                <span className="font-semibold">Room {r.room_number}</span>{' '}
                <span className="text-muted-foreground">
                  · Fl {r.floor} · {r.room_type}
                </span>
                {r.occupied_by ? (
                  <div className="text-muted-foreground truncate">
                    Guest: {r.occupied_by} ({r.booking_code})
                  </div>
                ) : null}
              </div>
              <div className="flex shrink-0 items-center gap-1">
                {r.status !== 'active' ? <StatusBadge status={r.status} /> : null}
                <StatusBadge status={r.housekeeping_status} />
              </div>
            </div>
          ))}
        </div>
      ) : (
        <div className="text-muted-foreground text-xs">No rooms match this filter.</div>
      )}
      <div className="flex items-center justify-between border-t pt-2 text-xs">
        <span className="text-muted-foreground">Showing {Math.min(15, data.rooms.length)} of {data.total_matching}</span>
        <Link to="/hotel/grid" className="text-primary font-semibold hover:underline">
          Open Room grid →
        </Link>
      </div>
    </div>
  )
}

export function ManagerEarningsCard({ data }: { data: ManagerEarningsData }) {
  const t = data.totals
  return (
    <div className="bg-card grid gap-2 rounded-xl border p-3 text-sm">
      <div className="flex items-center justify-between">
        <span className="inline-flex items-center gap-1.5 font-semibold">
          <IndianRupee className="size-4" /> Performance summary
        </span>
        <span className="text-muted-foreground text-xs">
          {shortDate(data.start)} → {shortDate(data.end)}
        </span>
      </div>
      <div className="grid grid-cols-2 gap-1.5 text-xs">
        <div className="bg-muted/50 rounded-lg px-2.5 py-2">
          <div className="text-muted-foreground">Gross / Net</div>
          <div className="font-semibold">
            {formatINR(t.gross)} / {formatINR(t.net)}
          </div>
        </div>
        <div className="bg-muted/50 rounded-lg px-2.5 py-2">
          <div className="text-muted-foreground">Bookings · Nights</div>
          <div className="font-semibold">
            {t.bookings} · {t.room_nights_sold}
          </div>
        </div>
        <div className="bg-muted/50 rounded-lg px-2.5 py-2">
          <div className="text-muted-foreground">Occupancy · ADR</div>
          <div className="font-semibold">
            {t.occupancy_pct}% · {formatINR(t.adr)}
          </div>
        </div>
        <div className="bg-muted/50 rounded-lg px-2.5 py-2">
          <div className="text-muted-foreground">RevPAR</div>
          <div className="font-semibold">{formatINR(t.revpar)}</div>
        </div>
      </div>
      <div className="flex justify-end border-t pt-2 text-xs">
        <Link to="/hotel/earnings" className="text-primary font-semibold hover:underline">
          Open Earnings report →
        </Link>
      </div>
    </div>
  )
}

export function ManagerReviewsCard({ data }: { data: ManagerReviewsData }) {
  return (
    <div className="bg-card grid gap-2 rounded-xl border p-3 text-sm">
      <div className="flex items-center justify-between">
        <span className="inline-flex items-center gap-1.5 font-semibold">
          <Star className="fill-brand-gold text-brand-gold size-4" /> {data.rating_avg.toFixed(1)} / 5
        </span>
        <span className="text-muted-foreground text-xs">{data.rating_count} verified reviews</span>
      </div>
      <div className="grid gap-1.5">
        {data.items.slice(0, 4).map((r) => (
          <div key={r.id} className="bg-muted/40 rounded-lg px-2.5 py-2 text-xs">
            <div className="flex items-center justify-between gap-2">
              <span className="truncate font-semibold">{r.title || 'Guest review'}</span>
              <span className="shrink-0 font-semibold">{r.overall}/5</span>
            </div>
            <p className="text-muted-foreground mt-0.5 line-clamp-2">{r.body}</p>
          </div>
        ))}
      </div>
      <div className="flex justify-end border-t pt-2 text-xs">
        <Link to="/hotel/reviews" className="text-primary font-semibold hover:underline">
          <CalendarCheck className="mr-1 inline size-3" /> Manage reviews →
        </Link>
      </div>
    </div>
  )
}
