import { useQuery, useQueryClient } from '@tanstack/react-query'
import {
  ArrowLeft,
  CalendarPlus,
  CalendarRange,
  CheckCircle2,
  Download,
  FileText,
  Loader2,
  MapPin,
  Phone,
  Star,
  XCircle,
} from 'lucide-react'
import { useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router'
import { toast } from 'sonner'

import { ErrorState, StatusBadge } from '@/components/states'
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { Textarea } from '@/components/ui/textarea'
import { canChangeDates, ChangeDatesDialog } from '@/features/booking/ChangeDatesDialog'
import { MockPaymentDialog } from '@/features/booking/MockPaymentDialog'
import type { BookingDetail, CancelPreview } from '@/features/booking/types'
import { usePayment } from '@/features/booking/usePayment'
import { apiDownload, apiFetch, errorMessage } from '@/lib/api'
import { dateTime, formatINR, longDate, MEAL_LABEL, STATUS_LABEL, titleCase } from '@/lib/format'
import type { RazorpayOptions } from '@/lib/razorpay'

export function useBooking(code: string, base = '/api/v1/bookings') {
  return useQuery({
    queryKey: ['booking', base, code],
    queryFn: () => apiFetch<BookingDetail>(`${base}/${code}`),
  })
}

export function PriceLines({ b }: { b: BookingDetail }) {
  return (
    <dl className="grid gap-2 text-sm">
      {b.rooms.map((r) => (
        <div key={r.id} className="flex justify-between gap-3">
          <dt className="text-muted-foreground">
            {r.room_type_name} · {r.nightly_prices.length} night
            {r.nightly_prices.length === 1 ? '' : 's'}
          </dt>
          <dd className="tabular-nums">{formatINR(r.subtotal)}</dd>
        </div>
      ))}
      {b.addons.map((a) => (
        <div key={a.name} className="flex justify-between gap-3">
          <dt className="text-muted-foreground">
            {a.name}
            {a.quantity > 1 ? ` × ${a.quantity}` : ''}
          </dt>
          <dd className="tabular-nums">{formatINR(a.total)}</dd>
        </div>
      ))}
      {b.discount ? (
        <div className="text-success flex justify-between">
          <dt>Discount</dt>
          <dd className="tabular-nums">−{formatINR(b.discount)}</dd>
        </div>
      ) : null}
      <div className="flex justify-between">
        <dt className="text-muted-foreground">Taxes</dt>
        <dd className="tabular-nums">{formatINR(b.tax)}</dd>
      </div>
      {b.extra_charges ? (
        <div className="flex justify-between">
          <dt className="text-muted-foreground">Charges at hotel</dt>
          <dd className="tabular-nums">{formatINR(b.extra_charges)}</dd>
        </div>
      ) : null}
      <div className="flex justify-between border-t pt-2 text-base font-extrabold">
        <dt>Total</dt>
        <dd className="tabular-nums">{formatINR(b.total + b.extra_charges)}</dd>
      </div>
      <div className="flex justify-between">
        <dt className="text-muted-foreground">Paid</dt>
        <dd className="tabular-nums">{formatINR(b.amount_paid)}</dd>
      </div>
      {b.amount_refunded ? (
        <div className="flex justify-between">
          <dt className="text-muted-foreground">Refunded</dt>
          <dd className="tabular-nums">{formatINR(b.amount_refunded)}</dd>
        </div>
      ) : null}
      {b.balance_due ? (
        <div className="text-warning flex justify-between font-semibold">
          <dt>Due at hotel</dt>
          <dd className="tabular-nums">{formatINR(b.balance_due)}</dd>
        </div>
      ) : null}
    </dl>
  )
}

export function BookingDetailPage() {
  const { code = '' } = useParams()
  const [params] = useSearchParams()
  const qc = useQueryClient()
  const { data: b, isPending, error, refetch } = useBooking(code)
  const [cancelOpen, setCancelOpen] = useState(false)
  const [changeOpen, setChangeOpen] = useState(false)
  const [preview, setPreview] = useState<CancelPreview | null>(null)
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)
  const { pay, mockOrder, resolveMock } = usePayment()

  if (isPending)
    return (
      <div className="mx-auto max-w-4xl px-4 py-10">
        <Skeleton className="h-96 rounded-2xl" />
      </div>
    )
  if (error || !b)
    return (
      <div className="mx-auto max-w-3xl px-4 py-16">
        <ErrorState error={error} onRetry={() => void refetch()} />
      </div>
    )

  const openCancel = async () => {
    try {
      setPreview(await apiFetch<CancelPreview>(`/api/v1/bookings/${b.code}/cancel-preview`))
      setCancelOpen(true)
    } catch (e) {
      toast.error(errorMessage(e))
    }
  }

  const doCancel = async () => {
    setBusy(true)
    try {
      const res = await apiFetch<{ refund_amount: number }>(`/api/v1/bookings/${b.code}/cancel`, {
        method: 'POST',
        body: { reason: reason || null },
      })
      toast.success(
        res.refund_amount
          ? `Cancelled. ${formatINR(res.refund_amount)} will be refunded.`
          : 'Booking cancelled.',
      )
      setCancelOpen(false)
      void qc.invalidateQueries({ queryKey: ['booking'] })
      void qc.invalidateQueries({ queryKey: ['my-bookings'] })
    } catch (e) {
      toast.error(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }

  const resumePayment = async () => {
    try {
      const res = await apiFetch<{ razorpay: RazorpayOptions | null }>(
        `/api/v1/bookings/${b.code}/checkout`,
      )
      if (!res.razorpay) return
      if ((await pay(res.razorpay)) === 'paid') {
        toast.success('Payment received!')
        void refetch()
      }
    } catch (e) {
      toast.error(errorMessage(e))
    }
  }

  const download = (path: string, name: string) =>
    apiDownload(`/api/v1/bookings/${b.code}/${path}`, name).catch((e) =>
      toast.error(errorMessage(e)),
    )
  const confirmed = ['confirmed', 'checked_in', 'checked_out', 'completed'].includes(b.status)

  return (
    <div className="mx-auto w-full max-w-[1536px] px-4 py-8 sm:px-6 lg:px-10">
      <Link
        to="/bookings"
        className="text-muted-foreground hover:text-foreground mb-4 inline-flex items-center gap-1 text-sm"
      >
        <ArrowLeft className="size-4" /> My bookings
      </Link>
      {params.get('new') && b.status === 'confirmed' ? (
        <div
          className="border-success/30 bg-success/10 mb-6 flex items-start gap-3 rounded-2xl border p-4"
          role="status"
        >
          <CheckCircle2 className="text-success mt-0.5 size-6 shrink-0" />
          <div>
            <p className="font-bold">You’re booked! {b.code}</p>
            <p className="text-sm">
              Your voucher has been emailed to {b.guest_details.email}. Show its QR code at
              check-in.
            </p>
          </div>
        </div>
      ) : null}
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <StatusBadge status={b.status} />
            <span className="text-muted-foreground text-sm">Booking {b.code}</span>
          </div>
          <h1 className="mt-1 text-2xl font-bold tracking-tight">
            <Link to={`/hotels/${b.hotel.slug}`} className="hover:underline">
              {b.hotel.name}
            </Link>
          </h1>
          <p className="text-muted-foreground flex items-center gap-1 text-sm">
            <MapPin className="size-3.5" /> {b.hotel.address}, {b.hotel.city}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {confirmed ? (
            <>
              <Button
                variant="outline"
                onClick={() => void download('voucher.pdf', `${b.code}-voucher.pdf`)}
              >
                <Download /> Voucher
              </Button>
              <Button
                variant="outline"
                onClick={() => void download('invoice.pdf', `${b.code}-invoice.pdf`)}
              >
                <FileText /> Invoice
              </Button>
              <Button
                variant="outline"
                onClick={() => void download('calendar.ics', `${b.code}.ics`)}
              >
                <CalendarPlus /> Add to calendar
              </Button>
            </>
          ) : null}
          {b.status === 'pending_payment' ? (
            <Button onClick={resumePayment}>Complete payment</Button>
          ) : null}
          {b.can_review ? (
            <Button variant="accent" asChild>
              <Link to={`/bookings/${b.code}/review`}>
                <Star /> Write a review
              </Link>
            </Button>
          ) : null}
        </div>
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-[1fr_340px]">
        <div className="grid content-start gap-6">
          <Card>
            <CardContent className="grid gap-4 pt-6 sm:grid-cols-3">
              <div>
                <div className="text-muted-foreground text-xs font-semibold uppercase">
                  Check-in
                </div>
                <div className="font-semibold">{longDate(b.check_in)}</div>
                <div className="text-muted-foreground text-sm">from {b.hotel.check_in_time}</div>
              </div>
              <div>
                <div className="text-muted-foreground text-xs font-semibold uppercase">
                  Check-out
                </div>
                <div className="font-semibold">{longDate(b.check_out)}</div>
                <div className="text-muted-foreground text-sm">by {b.hotel.check_out_time}</div>
              </div>
              <div>
                <div className="text-muted-foreground text-xs font-semibold uppercase">Guests</div>
                <div className="font-semibold">
                  {b.adults} adult{b.adults === 1 ? '' : 's'}
                  {b.children ? `, ${b.children} child${b.children === 1 ? '' : 'ren'}` : ''}
                </div>
                <div className="text-muted-foreground text-sm">{b.guest_details.name}</div>
              </div>
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>Rooms</CardTitle>
            </CardHeader>
            <CardContent className="grid gap-3">
              {b.rooms.map((r, i) => (
                <div key={r.id} className="rounded-xl border p-3 text-sm">
                  <div className="flex flex-wrap justify-between gap-2">
                    <span className="font-semibold">
                      Room {i + 1}: {r.room_type_name}
                    </span>
                    {r.room_number ? (
                      <span className="text-primary font-semibold">
                        Room {r.room_number} · floor {r.floor}
                      </span>
                    ) : null}
                  </div>
                  <div className="text-muted-foreground mt-1">
                    {MEAL_LABEL[r.meal_plan ?? ''] ?? r.rate_plan_name} ·{' '}
                    {r.floor_guaranteed
                      ? `${titleCase(r.floor_band ?? '')} floors (guaranteed)`
                      : 'Any floor'}{' '}
                    · {r.adults} adult{r.adults === 1 ? '' : 's'}
                    {r.children_ages.length ? `, children aged ${r.children_ages.join(', ')}` : ''}
                  </div>
                </div>
              ))}
              {b.special_requests || b.request_tags.length ? (
                <p className="text-muted-foreground text-sm">
                  Requests: {[...b.request_tags, b.special_requests].filter(Boolean).join(' · ')}
                </p>
              ) : null}
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>Timeline</CardTitle>
            </CardHeader>
            <CardContent>
              <ol className="relative grid gap-4 border-l pl-5">
                {b.events.map((e, i) => (
                  <li key={i} className="text-sm">
                    <span className="bg-primary absolute -left-1.5 mt-1.5 size-3 rounded-full" />
                    <div className="font-semibold">{STATUS_LABEL[e.to] ?? e.to}</div>
                    <div className="text-muted-foreground text-xs">
                      {dateTime(e.at)}
                      {e.reason ? ` · ${e.reason}` : ''}
                    </div>
                  </li>
                ))}
                {b.refunds.map((r) => (
                  <li key={r.id} className="text-sm">
                    <span className="bg-success absolute -left-1.5 mt-1.5 size-3 rounded-full" />
                    <div className="font-semibold">
                      Refund {formatINR(r.amount)} · {titleCase(r.status)}
                    </div>
                    <div className="text-muted-foreground text-xs">{dateTime(r.created_at)}</div>
                  </li>
                ))}
              </ol>
            </CardContent>
          </Card>
        </div>
        <aside className="grid content-start gap-6">
          <Card>
            <CardHeader>
              <CardTitle>Payment</CardTitle>
            </CardHeader>
            <CardContent>
              <PriceLines b={b} />
            </CardContent>
          </Card>
          <Card>
            <CardContent className="grid gap-3 pt-6 text-sm">
              <p className="font-semibold">{b.cancellation_policy.name ?? 'Cancellation policy'}</p>
              <p className="text-muted-foreground">{b.cancellation_policy.description}</p>
              {b.hotel.phone ? (
                <a
                  href={`tel:${b.hotel.phone}`}
                  className="text-primary flex items-center gap-1.5 font-semibold"
                >
                  <Phone className="size-4" /> Call the hotel
                </a>
              ) : null}
              {canChangeDates(b) ? (
                <Button variant="outline" onClick={() => setChangeOpen(true)}>
                  <CalendarRange /> Change dates
                </Button>
              ) : null}
              {['confirmed', 'pending_payment'].includes(b.status) ? (
                <Button variant="outline" className="text-destructive" onClick={openCancel}>
                  <XCircle /> Cancel booking
                </Button>
              ) : null}
            </CardContent>
          </Card>
        </aside>
      </div>

      <AlertDialog open={cancelOpen} onOpenChange={setCancelOpen}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Cancel booking {b.code}?</AlertDialogTitle>
            <AlertDialogDescription asChild>
              <div className="grid gap-2">
                {preview?.can_cancel ? (
                  <p>
                    You’ll get{' '}
                    <strong className="text-foreground">{formatINR(preview.refund_amount)}</strong>{' '}
                    back
                    {preview.amount_paid
                      ? ` of the ${formatINR(preview.amount_paid)} you paid`
                      : ''}{' '}
                    under the {preview.policy_name} policy. This can’t be undone.
                  </p>
                ) : (
                  <p>{preview?.reason}</p>
                )}
                <Textarea
                  placeholder="Reason (optional)"
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                  maxLength={500}
                  aria-label="Cancellation reason"
                />
              </div>
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Keep booking</AlertDialogCancel>
            <AlertDialogAction
              disabled={!preview?.can_cancel || busy}
              onClick={(e) => {
                e.preventDefault()
                void doCancel()
              }}
              className="bg-destructive hover:bg-destructive/90 text-white"
            >
              {busy ? <Loader2 className="animate-spin" /> : null} Cancel booking
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
      {changeOpen ? <ChangeDatesDialog b={b} onClose={() => setChangeOpen(false)} /> : null}
      <MockPaymentDialog order={mockOrder} onResult={resolveMock} />
    </div>
  )
}
