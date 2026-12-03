import {
  Building2,
  CreditCard,
  IndianRupee,
  ShieldAlert,
  Users,
} from 'lucide-react'
import { Link } from 'react-router'

import { StatusBadge } from '@/components/states'
import { Badge } from '@/components/ui/badge'
import { dateTime, formatINR, shortDate } from '@/lib/format'

interface AdminOverviewData {
  start: string
  end: string
  totals: {
    bookings: number
    gmv: number
    commission: number
    cancellation_rate: number
    active_hotels: number
    pending_hotels: number
    new_users: number
    chatbot_bookings: number
    pending_cancel_requests: number
    reported_reviews: number
  }
  top_hotels: Array<{ hotel_id: string; name: string; city: string; gmv: number }>
  top_cities: Array<{ city: string; gmv: number }>
}

interface AdminQueuesData {
  pending_hotels: Array<{
    id: string
    name: string
    city: string
    star_category: number
    owner_email: string
  }>
  cancel_requests: Array<{
    id: string
    booking_code: string
    hotel: string
    reason: string
  }>
  reported_reviews: Array<{
    report_id: string
    review_id: string
    hotel: string
    overall: number
    title: string
    reason: string
  }>
}

interface AdminHotelItem {
  id: string
  name: string
  city: string
  star_category: number
  status: string
  owner_email: string
  rooms: number
  rating_avg: number
  featured: boolean
}

interface AdminBookingItem {
  code: string
  status: string
  hotel_name: string
  guest_name: string
  check_in: string
  check_out: string
  total: number
  amount_paid: number
}

interface AdminUserItem {
  id: string
  email: string
  full_name: string
  role: string
  is_super_admin: boolean
  status: string
  auth_provider: string
}

interface AdminPaymentsData {
  payments: Array<{
    id: string
    booking_code: string
    amount: number
    status: string
    purpose: string
    method?: string | null
    error?: string | null
    created_at: string
  }>
  refunds: Array<{
    id: string
    booking_code: string
    amount: number
    status: string
    reason: string
    error?: string | null
    created_at: string
  }>
}

interface AdminAuditItem {
  id: string
  actor: string
  action: string
  entity: string
  entity_id?: string | null
  outcome: string
  request_id?: string | null
  ip?: string | null
  at: string
}

interface AdminPayoutsData {
  start: string
  end: string
  total_gross: number
  total_commission: number
  total_net: number
  items: Array<{
    hotel_id: string
    hotel: string
    city: string
    gross: number
    commission: number
    net_payable: number
    entries: number
  }>
}

export function AdminOverviewCard({ data }: { data: AdminOverviewData }) {
  const t = data.totals
  return (
    <div className="bg-card grid gap-2.5 rounded-xl border p-3 text-sm">
      <div className="flex items-center justify-between gap-2">
        <span className="inline-flex items-center gap-1.5 font-semibold">
          <IndianRupee className="size-4" /> Platform overview
        </span>
        <span className="text-muted-foreground text-xs">
          {shortDate(data.start)} → {shortDate(data.end)}
        </span>
      </div>
      <div className="grid grid-cols-2 gap-1.5 text-xs">
        <div className="bg-muted/50 rounded-lg px-2.5 py-2">
          <div className="text-muted-foreground">GMV · Commission</div>
          <div className="font-semibold">
            {formatINR(t.gmv)} · {formatINR(t.commission)}
          </div>
        </div>
        <div className="bg-muted/50 rounded-lg px-2.5 py-2">
          <div className="text-muted-foreground">Bookings · AI share</div>
          <div className="font-semibold">
            {t.bookings} · {t.chatbot_bookings} bot
          </div>
        </div>
        <div className="bg-muted/50 rounded-lg px-2.5 py-2">
          <div className="text-muted-foreground">Hotels</div>
          <div className="font-semibold">
            {t.active_hotels} active · {t.pending_hotels} pending
          </div>
        </div>
        <div className="bg-muted/50 rounded-lg px-2.5 py-2">
          <div className="text-muted-foreground">Queues · Users</div>
          <div className="font-semibold">
            {t.pending_cancel_requests + t.reported_reviews} alerts · +{t.new_users} users
          </div>
        </div>
      </div>
      {data.top_hotels.length ? (
        <div className="grid gap-1 border-t pt-2 text-xs">
          <div className="text-muted-foreground font-medium">Top hotels</div>
          {data.top_hotels.slice(0, 3).map((h) => (
            <Link
              key={h.hotel_id}
              to={`/admin/hotels/${h.hotel_id}`}
              className="hover:bg-muted flex items-center justify-between rounded-lg px-2 py-1"
            >
              <span className="truncate font-medium">
                {h.name} · {h.city}
              </span>
              <span className="shrink-0 font-semibold">{formatINR(h.gmv)}</span>
            </Link>
          ))}
        </div>
      ) : null}
      <div className="flex justify-end border-t pt-2 text-xs">
        <Link to="/admin" className="text-primary font-semibold hover:underline">
          Open Overview →
        </Link>
      </div>
    </div>
  )
}

export function AdminQueuesCard({ data }: { data: AdminQueuesData }) {
  return (
    <div className="bg-card grid gap-2.5 rounded-xl border p-3 text-sm">
      <div className="flex flex-wrap gap-1.5 text-xs">
        <Badge variant="outline">{data.pending_hotels.length} pending hotels</Badge>
        <Badge variant="outline">{data.cancel_requests.length} cancel requests</Badge>
        <Badge variant="outline">{data.reported_reviews.length} reported reviews</Badge>
      </div>
      {data.pending_hotels.length ? (
        <div className="grid gap-1 border-t pt-2 text-xs">
          <div className="text-muted-foreground font-medium">Pending hotels</div>
          {data.pending_hotels.slice(0, 3).map((h) => (
            <Link
              key={h.id}
              to={`/admin/hotels/${h.id}`}
              className="hover:bg-muted flex items-center justify-between gap-2 rounded-lg px-2 py-1"
            >
              <span className="truncate font-medium">
                {h.name} · {h.city}
              </span>
              <span className="text-muted-foreground shrink-0">{h.star_category}★</span>
            </Link>
          ))}
        </div>
      ) : null}
      {data.cancel_requests.length ? (
        <div className="grid gap-1 border-t pt-2 text-xs">
          <div className="text-muted-foreground font-medium">Cancel requests</div>
          {data.cancel_requests.slice(0, 3).map((c) => (
            <Link
              key={c.id}
              to={`/admin/bookings/${c.booking_code}`}
              className="hover:bg-muted flex items-center justify-between gap-2 rounded-lg px-2 py-1"
            >
              <span className="truncate font-medium">
                {c.booking_code} · {c.hotel}
              </span>
              <span className="text-muted-foreground truncate">{c.reason}</span>
            </Link>
          ))}
        </div>
      ) : null}
      {data.reported_reviews.length ? (
        <div className="grid gap-1 border-t pt-2 text-xs">
          <div className="text-muted-foreground font-medium">Reported reviews</div>
          {data.reported_reviews.slice(0, 3).map((r) => (
            <Link
              key={r.report_id}
              to="/admin/moderation"
              className="hover:bg-muted flex items-center justify-between gap-2 rounded-lg px-2 py-1"
            >
              <span className="truncate font-medium">
                {r.hotel} · {r.overall}★
              </span>
              <span className="text-muted-foreground truncate">{r.reason}</span>
            </Link>
          ))}
        </div>
      ) : null}
      <div className="flex justify-between border-t pt-2 text-xs">
        <Link to="/admin/hotels" className="text-primary font-semibold hover:underline">
          Hotels queue →
        </Link>
        <Link to="/admin/moderation" className="text-primary font-semibold hover:underline">
          Moderation →
        </Link>
      </div>
    </div>
  )
}

export function AdminHotelsCard({ data }: { data: { items: AdminHotelItem[] } }) {
  return (
    <div className="grid gap-2">
      {data.items.slice(0, 6).map((h) => (
        <Link
          key={h.id}
          to={`/admin/hotels/${h.id}`}
          className="bg-card hover:border-primary flex items-center justify-between gap-2 rounded-xl border p-3 text-sm transition-colors"
        >
          <div className="min-w-0">
            <div className="flex items-center gap-1.5 font-semibold">
              <Building2 className="size-3.5 shrink-0" />
              <span className="truncate">{h.name}</span>
            </div>
            <div className="text-muted-foreground truncate text-xs">
              {h.city} · {h.star_category}★ · {h.rooms} rms · {h.owner_email}
            </div>
          </div>
          <StatusBadge status={h.status} />
        </Link>
      ))}
    </div>
  )
}

export function AdminBookingsCard({ data }: { data: { items: AdminBookingItem[] } }) {
  return (
    <div className="grid gap-2">
      {data.items.slice(0, 6).map((b) => (
        <Link
          key={b.code}
          to={`/admin/bookings/${b.code}`}
          className="bg-card hover:border-primary flex items-center justify-between gap-2 rounded-xl border p-3 text-sm transition-colors"
        >
          <div className="min-w-0">
            <div className="truncate font-semibold">
              {b.code} · {b.hotel_name}
            </div>
            <div className="text-muted-foreground truncate text-xs">
              {b.guest_name} · {shortDate(b.check_in)} → {shortDate(b.check_out)} ·{' '}
              {formatINR(b.total)}
            </div>
          </div>
          <StatusBadge status={b.status} />
        </Link>
      ))}
    </div>
  )
}

export function AdminUsersCard({ data }: { data: { items: AdminUserItem[] } }) {
  return (
    <div className="bg-card grid gap-2 rounded-xl border p-3 text-sm">
      <div className="flex items-center justify-between">
        <span className="inline-flex items-center gap-1.5 font-semibold">
          <Users className="size-4" /> Users ({data.items.length})
        </span>
        <Link to="/admin/users" className="text-primary text-xs font-semibold hover:underline">
          Open Users →
        </Link>
      </div>
      <div className="grid gap-1.5">
        {data.items.slice(0, 6).map((u) => (
          <div
            key={u.id}
            className="bg-muted/40 flex items-center justify-between gap-2 rounded-lg px-2.5 py-1.5 text-xs"
          >
            <div className="min-w-0">
              <div className="truncate font-semibold">{u.full_name}</div>
              <div className="text-muted-foreground truncate">
                {u.email} · {u.auth_provider}
              </div>
            </div>
            <div className="flex shrink-0 items-center gap-1">
              <Badge variant="outline" className="capitalize">
                {u.is_super_admin ? 'super admin' : u.role}
              </Badge>
              <StatusBadge status={u.status} />
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}

export function AdminPaymentsCard({ data }: { data: AdminPaymentsData }) {
  return (
    <div className="bg-card grid gap-2.5 rounded-xl border p-3 text-sm">
      <div className="flex items-center justify-between">
        <span className="inline-flex items-center gap-1.5 font-semibold">
          <CreditCard className="size-4" /> Payments &amp; refunds
        </span>
        <Link to="/admin/payments" className="text-primary text-xs font-semibold hover:underline">
          Open Payments →
        </Link>
      </div>
      <div className="grid gap-1.5 text-xs">
        {data.payments.slice(0, 5).map((p) => (
          <Link
            key={p.id}
            to={`/admin/bookings/${p.booking_code}`}
            className="bg-muted/40 hover:bg-muted flex items-center justify-between gap-2 rounded-lg px-2.5 py-1.5"
          >
            <div className="min-w-0">
              <div className="font-semibold">
                {p.booking_code} · {formatINR(p.amount)}
              </div>
              {p.error ? (
                <div className="text-destructive truncate">{p.error}</div>
              ) : (
                <div className="text-muted-foreground truncate">
                  {p.purpose} · {p.method ?? 'n/a'}
                </div>
              )}
            </div>
            <StatusBadge status={p.status} />
          </Link>
        ))}
      </div>
      {data.refunds.length ? (
        <div className="border-t pt-2 text-xs">
          <div className="text-muted-foreground mb-1 font-medium">
            Recent refunds ({data.refunds.length})
          </div>
          {data.refunds.slice(0, 3).map((r) => (
            <div key={r.id} className="flex items-center justify-between gap-2 py-0.5">
              <span className="truncate">
                {r.booking_code} · {formatINR(r.amount)} ({r.reason})
              </span>
              <StatusBadge status={r.status} />
            </div>
          ))}
        </div>
      ) : null}
    </div>
  )
}

export function AdminAuditLogsCard({ data }: { data: { items: AdminAuditItem[] } }) {
  return (
    <div className="bg-card grid gap-2 rounded-xl border p-3 text-sm">
      <div className="flex items-center justify-between">
        <span className="inline-flex items-center gap-1.5 font-semibold">
          <ShieldAlert className="size-4" /> Security &amp; audit logs
        </span>
        <Link to="/admin/audit" className="text-primary text-xs font-semibold hover:underline">
          Full audit log →
        </Link>
      </div>
      <div className="grid max-h-60 gap-1.5 overflow-y-auto pr-1 text-xs">
        {data.items.slice(0, 8).map((a) => (
          <div key={a.id} className="bg-muted/40 rounded-lg px-2.5 py-1.5">
            <div className="flex items-center justify-between gap-2">
              <span className="font-mono font-semibold">{a.action}</span>
              <Badge
                variant={a.outcome === 'denied' ? 'destructive' : 'outline'}
                className="text-[10px]"
              >
                {a.outcome}
              </Badge>
            </div>
            <div className="text-muted-foreground mt-0.5 truncate">
              {a.actor} · {a.ip ?? 'no-ip'} · {dateTime(a.at)}
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}

export function AdminPayoutsCard({ data }: { data: AdminPayoutsData }) {
  return (
    <div className="bg-card grid gap-2 rounded-xl border p-3 text-sm">
      <div className="flex items-center justify-between">
        <span className="font-semibold">Payouts report</span>
        <span className="text-muted-foreground text-xs">
          {shortDate(data.start)} → {shortDate(data.end)}
        </span>
      </div>
      <div className="grid grid-cols-3 gap-1.5 text-xs">
        <div className="bg-muted/50 rounded-lg px-2 py-1.5">
          <div className="text-muted-foreground">Gross</div>
          <div className="font-semibold">{formatINR(data.total_gross)}</div>
        </div>
        <div className="bg-muted/50 rounded-lg px-2 py-1.5">
          <div className="text-muted-foreground">Commission</div>
          <div className="font-semibold">{formatINR(data.total_commission)}</div>
        </div>
        <div className="bg-muted/50 rounded-lg px-2 py-1.5">
          <div className="text-muted-foreground">Net payable</div>
          <div className="font-semibold">{formatINR(data.total_net)}</div>
        </div>
      </div>
      {data.items.slice(0, 4).map((p) => (
        <div key={p.hotel_id} className="flex items-center justify-between gap-2 text-xs">
          <span className="truncate">
            {p.hotel} · {p.city}
          </span>
          <span className="shrink-0 font-semibold">{formatINR(p.net_payable)}</span>
        </div>
      ))}
    </div>
  )
}
