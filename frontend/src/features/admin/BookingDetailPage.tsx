import { ArrowLeft, Ban, Undo2 } from 'lucide-react'
import { useState } from 'react'
import { Link, useParams } from 'react-router'

import { Field } from '@/components/form'
import { RiskBadge } from '@/components/risk-badge'
import { ErrorState, StatusBadge } from '@/components/states'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Checkbox } from '@/components/ui/checkbox'
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { Textarea } from '@/components/ui/textarea'
import { PriceLines, useBooking } from '@/features/booking/BookingDetailPage'
import { dateTime, formatINR, longDate, STATUS_LABEL } from '@/lib/format'
import { rupeesToPaise, useApiAction } from '@/lib/hooks'

export function AdminBookingDetailPage() {
  const { code = '' } = useParams()
  const { data: b, isPending, error, refetch } = useBooking(code)
  const [dialog, setDialog] = useState<'cancel' | 'refund' | null>(null)
  const [reason, setReason] = useState('')
  const [full, setFull] = useState(true)
  const [amount, setAmount] = useState('')
  const act = useApiAction<{ path: string; body: unknown }>(
    ({ path, body }) => ({ path: `/api/v1/admin/bookings/${code}/${path}`, body }),
    { success: 'Done', invalidate: [['booking'], ['admin-bookings']] },
  )

  if (isPending) return <Skeleton className="h-96" />
  if (error || !b) return <ErrorState error={error} onRetry={() => void refetch()} />
  const refundable = b.amount_paid - b.amount_refunded

  return (
    <>
      <Link
        to="/admin/bookings"
        className="text-muted-foreground hover:text-foreground mb-4 inline-flex items-center gap-1 text-sm"
      >
        <ArrowLeft className="size-4" /> Bookings
      </Link>
      <div className="mb-6 flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <StatusBadge status={b.status} />
            <RiskBadge risk={b.guest_risk} />
            <span className="text-muted-foreground font-mono text-sm">{b.code}</span>
            <span className="text-muted-foreground text-xs">via {b.source}</span>
          </div>
          <h1 className="mt-1 text-2xl font-bold tracking-tight">{b.hotel.name}</h1>
          <p className="text-muted-foreground text-sm">
            {b.guest_details.name} · {b.guest_details.email} · {b.guest_details.phone}
          </p>
        </div>
        <div className="flex gap-2">
          {['confirmed', 'pending_payment'].includes(b.status) ? (
            <Button
              variant="outline"
              className="text-destructive"
              onClick={() => setDialog('cancel')}
            >
              <Ban /> Cancel booking
            </Button>
          ) : null}
          {refundable > 0 ? (
            <Button
              variant="outline"
              onClick={() => {
                setAmount(String(refundable / 100))
                setDialog('refund')
              }}
            >
              <Undo2 /> Refund
            </Button>
          ) : null}
        </div>
      </div>
      <div className="grid gap-6 lg:grid-cols-[1fr_340px]">
        <div className="grid content-start gap-6">
          <Card>
            <CardContent className="grid gap-2 pt-6 text-sm sm:grid-cols-3">
              <div>
                <div className="text-muted-foreground text-xs uppercase">Stay</div>
                {longDate(b.check_in)} → {longDate(b.check_out)}
              </div>
              <div>
                <div className="text-muted-foreground text-xs uppercase">Rooms</div>
                {b.rooms
                  .map((r) => `${r.room_type_name}${r.room_number ? ` (${r.room_number})` : ''}`)
                  .join(', ')}
              </div>
              <div>
                <div className="text-muted-foreground text-xs uppercase">Payment option</div>
                {b.payment_option.replace(/_/g, ' ')}
              </div>
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Payments & refunds</CardTitle>
            </CardHeader>
            <CardContent className="grid gap-2 text-sm">
              {b.payments.map((p) => (
                <div key={p.id} className="flex justify-between gap-2">
                  <span>
                    {p.purpose} · {p.method ?? '—'} · <StatusBadge status={p.status} />
                  </span>
                  <span className="tabular-nums">
                    {formatINR(p.amount)}{' '}
                    <span className="text-muted-foreground text-xs">{dateTime(p.created_at)}</span>
                  </span>
                </div>
              ))}
              {b.refunds.map((r) => (
                <div key={r.id} className="text-success flex justify-between gap-2">
                  <span>
                    Refund · {r.reason} · {r.status}
                  </span>
                  <span className="tabular-nums">−{formatINR(r.amount)}</span>
                </div>
              ))}
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Event log</CardTitle>
            </CardHeader>
            <CardContent className="grid gap-1.5 text-sm">
              {b.events.map((e, i) => (
                <div key={i} className="flex justify-between gap-3">
                  <span>
                    {e.from ? `${STATUS_LABEL[e.from] ?? e.from} → ` : ''}
                    {STATUS_LABEL[e.to] ?? e.to}
                    {e.reason ? <span className="text-muted-foreground"> · {e.reason}</span> : null}
                  </span>
                  <span className="text-muted-foreground text-xs whitespace-nowrap">
                    {dateTime(e.at)}
                  </span>
                </div>
              ))}
            </CardContent>
          </Card>
        </div>
        <Card className="self-start">
          <CardHeader>
            <CardTitle className="text-base">Amounts</CardTitle>
          </CardHeader>
          <CardContent>
            <PriceLines b={b} />
          </CardContent>
        </Card>
      </div>
      <Dialog open={!!dialog} onOpenChange={(o) => !o && setDialog(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>
              {dialog === 'cancel' ? 'Cancel on behalf of the guest' : 'Issue a refund'}
            </DialogTitle>
          </DialogHeader>
          <div className="grid gap-3">
            {dialog === 'refund' ? (
              <Field label={`Amount (₹, max ${formatINR(refundable)})`} htmlFor="amt">
                <Input
                  id="amt"
                  inputMode="decimal"
                  value={amount}
                  onChange={(e) => setAmount(e.target.value.replace(/[^\d.]/g, ''))}
                />
              </Field>
            ) : (
              <label className="flex items-center gap-2 text-sm">
                <Checkbox checked={full} onCheckedChange={(c) => setFull(!!c)} /> Refund in full
                (otherwise the cancellation policy applies)
              </label>
            )}
            <Textarea
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="Reason (recorded in the audit log)"
              aria-label="Reason"
            />
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setDialog(null)}>
              Back
            </Button>
            <Button
              variant={dialog === 'cancel' ? 'destructive' : 'default'}
              disabled={
                reason.trim().length < 5 || act.isPending || (dialog === 'refund' && !amount)
              }
              onClick={() =>
                act.mutate(
                  dialog === 'cancel'
                    ? { path: 'cancel', body: { reason, full_refund: full } }
                    : { path: 'refund', body: { amount: rupeesToPaise(amount), reason } },
                  {
                    onSuccess: () => {
                      setDialog(null)
                      setReason('')
                    },
                  },
                )
              }
            >
              Confirm
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  )
}
