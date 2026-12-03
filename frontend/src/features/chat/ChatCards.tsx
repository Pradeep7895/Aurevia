import { CheckCircle2, CreditCard, MapPin, Navigation, XCircle } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'
import { toast } from 'sonner'

import { RatingPill, Stars } from '@/components/rating'
import { StatusBadge } from '@/components/states'
import { Button } from '@/components/ui/button'
import type { BookingSummary } from '@/features/booking/types'
import { usePayment } from '@/features/booking/usePayment'
import { MockPaymentDialog } from '@/features/booking/MockPaymentDialog'
import type { Availability, Quote, SearchItem } from '@/features/hotels/types'
import {
  AdminAuditLogsCard,
  AdminBookingsCard,
  AdminHotelsCard,
  AdminOverviewCard,
  AdminPaymentsCard,
  AdminPayoutsCard,
  AdminQueuesCard,
  AdminUsersCard,
} from '@/features/chat/AdminChatCards'
import {
  ManagerBookingDetailCard,
  ManagerBookingsCard,
  ManagerEarningsCard,
  ManagerReviewsCard,
  ManagerRoomsCard,
  ManagerTodayCard,
} from '@/features/chat/ManagerChatCards'
import type { Card, Interrupt } from '@/features/chat/useChat'
import { errorMessage } from '@/lib/api'
import { formatINR, MEAL_LABEL, shortDate } from '@/lib/format'
import type { RazorpayOptions } from '@/lib/razorpay'

function HotelList({
  data,
}: {
  data: { items: SearchItem[]; check_in: string; check_out: string }
}) {
  return (
    <div className="grid gap-2">
      {data.items.slice(0, 5).map((h) => (
        <Link
          key={h.id}
          to={`/hotels/${h.slug}?ci=${data.check_in}&co=${data.check_out}`}
          className="bg-card hover:border-primary flex gap-3 rounded-xl border p-2 transition-colors"
        >
          {h.photos[0] ? (
            <img src={h.photos[0]} alt="" className="size-16 shrink-0 rounded-lg object-cover" />
          ) : null}
          <div className="min-w-0 flex-1 text-sm">
            <div className="flex items-center gap-1">
              <Stars count={h.star_category} />
            </div>
            <div className="truncate font-semibold">{h.name}</div>
            <div className="text-muted-foreground flex items-center gap-1 text-xs">
              {h.distance_from_user_km !== null ? (
                <>
                  <Navigation className="size-3" /> {h.distance_from_user_km} km away
                </>
              ) : (
                <>
                  <MapPin className="size-3" /> {h.city}
                </>
              )}
              {h.rating_count ? ` · ${h.rating_avg.toFixed(1)}★ (${h.rating_count})` : ''}
            </div>
          </div>
          <div className="shrink-0 text-right text-sm">
            <div className="font-bold">{h.from_price ? formatINR(h.from_price) : '—'}</div>
            <div className="text-muted-foreground text-[10px]">/ night</div>
          </div>
        </Link>
      ))}
    </div>
  )
}

function RoomOptions({
  data,
}: {
  data: Availability & { hotel_name: string; hotel_slug: string }
}) {
  return (
    <div className="bg-card grid gap-2 rounded-xl border p-3 text-sm">
      <div className="font-semibold">
        {data.hotel_name} · {shortDate(data.check_in)} → {shortDate(data.check_out)}
      </div>
      {data.room_types
        .filter((r) => r.available && r.fits[0])
        .map((rt) => {
          const cheapest = rt.bands
            .filter((b) => b.available)
            .flatMap((b) => b.plans)
            .sort((a, b) => a.total - b.total)[0]
          return (
            <div key={rt.room_type_id} className="flex justify-between gap-2 border-t pt-2">
              <span>
                {rt.name}{' '}
                <span className="text-muted-foreground text-xs">· {rt.available} left</span>
              </span>
              {cheapest ? (
                <span className="font-semibold">from {formatINR(cheapest.total)}</span>
              ) : null}
            </div>
          )
        })}
      <Link
        to={`/hotels/${data.hotel_slug}?ci=${data.check_in}&co=${data.check_out}`}
        className="text-primary text-xs font-semibold"
      >
        See floors and meal plans →
      </Link>
    </div>
  )
}

function PriceBreakdown({ data }: { data: Quote }) {
  return (
    <div className="bg-card grid gap-1 rounded-xl border p-3 text-sm">
      {data.rooms.map((r, i) => (
        <div key={i} className="flex justify-between">
          <span>
            {r.room_type_name} · {MEAL_LABEL[r.meal_plan]}
          </span>
          <span>{formatINR(r.subtotal)}</span>
        </div>
      ))}
      {data.addons_subtotal ? (
        <div className="flex justify-between">
          <span>Add-ons</span>
          <span>{formatINR(data.addons_subtotal)}</span>
        </div>
      ) : null}
      <div className="text-muted-foreground flex justify-between">
        <span>Taxes</span>
        <span>{formatINR(data.tax)}</span>
      </div>
      <div className="flex justify-between border-t pt-1 font-bold">
        <span>Total</span>
        <span>{formatINR(data.total)}</span>
      </div>
      <div className="text-muted-foreground text-xs">{data.cancellation.description}</div>
    </div>
  )
}

function BookingConfirm({
  data,
  interrupt,
  onResume,
}: {
  data: Record<string, unknown>
  interrupt: Interrupt | null
  onResume: (r: 'paid' | 'cancelled' | 'confirm' | 'decline') => void
}) {
  const { pay, mockOrder, resolveMock } = usePayment()
  const [busy, setBusy] = useState(false)
  const b = data as unknown as BookingSummary & {
    razorpay: RazorpayOptions | null
    pay_at_hotel?: boolean
    rooms: {
      room_type_name: string
      rate_plan_name: string
      floor_band: string | null
      floor_guaranteed: boolean
    }[]
    tax: number
  }
  const activeConfirm = interrupt?.type === 'confirm' && interrupt.booking_code === b.code
  const activePay = interrupt?.type === 'payment' && interrupt.booking_code === b.code
  const active = activeConfirm || activePay
  const doPay = async () => {
    if (!b.razorpay) return
    setBusy(true)
    try {
      const outcome = await pay(b.razorpay)
      onResume(outcome === 'paid' ? 'paid' : 'cancelled')
    } catch (e) {
      toast.error(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="border-primary/40 bg-primary/5 grid gap-2 rounded-xl border p-3 text-sm">
      <div className="flex items-center justify-between">
        <span className="font-bold">{b.hotel_name}</span>
        <span className="text-muted-foreground font-mono text-xs">{b.code}</span>
      </div>
      <div className="text-muted-foreground">
        {shortDate(b.check_in)} → {shortDate(b.check_out)} · {b.nights} night
        {b.nights === 1 ? '' : 's'} · {b.adults} adults
      </div>
      {b.rooms?.map((r, i) => (
        <div key={i}>
          {r.room_type_name} · {r.rate_plan_name} ·{' '}
          {r.floor_guaranteed ? `${r.floor_band} floors` : 'any floor'}
        </div>
      ))}
      <div className="flex justify-between border-t pt-2 text-base font-bold">
        <span>Total{b.pay_at_hotel ? ' (Pay at hotel)' : ''}</span>
        <span>{formatINR(b.total)}</span>
      </div>
      {active ? (
        activeConfirm ? (
          <div className="grid grid-cols-2 gap-2">
            <Button variant="outline" size="sm" onClick={() => onResume('decline')}>
              Not now
            </Button>
            <Button size="sm" onClick={() => onResume('confirm')}>
              Confirm booking
            </Button>
          </div>
        ) : (
          <div className="grid grid-cols-2 gap-2">
            <Button
              variant="outline"
              size="sm"
              disabled={busy}
              onClick={() => onResume('cancelled')}
            >
              Not now
            </Button>
            <Button size="sm" disabled={busy} onClick={doPay}>
              <CreditCard /> Confirm & pay
            </Button>
          </div>
        )
      ) : b.code.startsWith('DRAFT-') ? (
        <p className="text-muted-foreground text-xs">Pay-at-hotel quote · Awaiting confirmation.</p>
      ) : (
        <p className="text-muted-foreground text-xs">
          Room was held for 10 minutes.{' '}
          <Link to={`/bookings/${b.code}`} className="text-primary font-semibold">
            Open booking
          </Link>
        </p>
      )}
      <MockPaymentDialog order={mockOrder} onResult={resolveMock} />
    </div>
  )
}

function CancelConfirm({
  data,
  interrupt,
  onResume,
}: {
  data: Record<string, unknown>
  interrupt: Interrupt | null
  onResume: (r: 'confirm' | 'decline') => void
}) {
  const code = String(data.code)
  const active = interrupt?.type === 'cancel' && interrupt.booking_code === code
  return (
    <div className="border-destructive/40 bg-destructive/5 grid gap-2 rounded-xl border p-3 text-sm">
      <div className="font-bold">Cancel {code}?</div>
      <div>
        Refund: <strong>{formatINR(Number(data.refund_amount))}</strong> of{' '}
        {formatINR(Number(data.amount_paid))} paid ({String(data.policy_name)} policy). This can’t
        be undone.
      </div>
      {active ? (
        <div className="grid grid-cols-2 gap-2">
          <Button variant="outline" size="sm" onClick={() => onResume('decline')}>
            Keep booking
          </Button>
          <Button variant="destructive" size="sm" onClick={() => onResume('confirm')}>
            Cancel booking
          </Button>
        </div>
      ) : null}
    </div>
  )
}

function BookingList({ data }: { data: { items: BookingSummary[] } }) {
  return (
    <div className="grid gap-2">
      {data.items.map((b) => (
        <Link
          key={b.code}
          to={`/bookings/${b.code}`}
          className="bg-card hover:border-primary flex items-center justify-between gap-2 rounded-xl border p-3 text-sm"
        >
          <span className="min-w-0">
            <span className="block truncate font-semibold">{b.hotel_name}</span>
            <span className="text-muted-foreground text-xs">
              {b.code} · {shortDate(b.check_in)} → {shortDate(b.check_out)}
            </span>
          </span>
          <StatusBadge status={b.status} />
        </Link>
      ))}
    </div>
  )
}

function BookingStatusCard({ data }: { data: Record<string, unknown> }) {
  const ok = ['confirmed'].includes(String(data.status))
  return (
    <Link
      to={`/bookings/${String(data.code)}`}
      className={`flex items-center gap-2 rounded-xl border p-3 text-sm ${ok ? 'border-success/40 bg-success/10' : 'bg-card'}`}
    >
      {ok ? (
        <CheckCircle2 className="text-success size-5" />
      ) : (
        <XCircle className="text-muted-foreground size-5" />
      )}
      <span>
        Booking <strong>{String(data.code)}</strong> is {String(data.status).replace(/_/g, ' ')}
        {data.refund_amount ? ` · refund ${formatINR(Number(data.refund_amount))}` : ''}
      </span>
    </Link>
  )
}

export function ChatCard({
  card,
  interrupt,
  onResume,
}: {
  card: Card
  interrupt: Interrupt | null
  onResume: (r: 'paid' | 'cancelled' | 'confirm' | 'decline') => void
}) {
  const d = card.data
  switch (card.card) {
    case 'hotel_list':
      return <HotelList data={d as never} />
    case 'hotel_detail':
      return (
        <Link
          to={`/hotels/${String(d.slug)}`}
          className="bg-card flex gap-3 rounded-xl border p-2 text-sm"
        >
          {(d.photos as string[])[0] ? (
            <img
              src={(d.photos as string[])[0]}
              alt=""
              className="size-16 rounded-lg object-cover"
            />
          ) : null}
          <div>
            <div className="font-semibold">{String(d.name)}</div>
            <div className="text-muted-foreground text-xs">{String(d.city)}</div>
            <RatingPill rating={Number(d.rating_avg)} count={Number(d.rating_count)} size="sm" />
          </div>
        </Link>
      )
    case 'room_options':
      return <RoomOptions data={d as never} />
    case 'price_breakdown':
      return <PriceBreakdown data={d as never} />
    case 'booking_confirm':
      return <BookingConfirm data={d} interrupt={interrupt} onResume={onResume} />
    case 'booking_confirmed':
    case 'booking_status':
      return (
        <BookingStatusCard
          data={card.card === 'booking_confirmed' ? { code: d.code, status: d.status } : d}
        />
      )
    case 'cancel_confirm':
      return <CancelConfirm data={d} interrupt={interrupt} onResume={onResume} />
    case 'booking_list':
      return <BookingList data={d as never} />
    case 'manager_today':
      return <ManagerTodayCard data={d as never} />
    case 'manager_bookings':
      return <ManagerBookingsCard data={d as never} />
    case 'manager_booking_detail':
      return <ManagerBookingDetailCard data={d as never} />
    case 'manager_rooms':
      return <ManagerRoomsCard data={d as never} />
    case 'manager_earnings':
      return <ManagerEarningsCard data={d as never} />
    case 'manager_reviews':
      return <ManagerReviewsCard data={d as never} />
    case 'admin_overview':
      return <AdminOverviewCard data={d as never} />
    case 'admin_queues':
      return <AdminQueuesCard data={d as never} />
    case 'admin_hotels':
      return <AdminHotelsCard data={d as never} />
    case 'admin_bookings':
      return <AdminBookingsCard data={d as never} />
    case 'admin_users':
      return <AdminUsersCard data={d as never} />
    case 'admin_payments':
      return <AdminPaymentsCard data={d as never} />
    case 'admin_audit_logs':
      return <AdminAuditLogsCard data={d as never} />
    case 'admin_payouts':
      return <AdminPayoutsCard data={d as never} />
    default:
      return null
  }
}
