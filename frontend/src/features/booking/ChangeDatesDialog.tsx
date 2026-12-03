import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Loader2 } from 'lucide-react'
import { useState } from 'react'
import { toast } from 'sonner'

import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import type { BookingDetail, ChangePreview } from '@/features/booking/types'
import { DateRangeField } from '@/features/search/DateRangeField'
import { apiFetch, errorMessage } from '@/lib/api'
import { formatINR } from '@/lib/format'

/** Whether the guest can still move this stay online (same rule as the API). */
export function canChangeDates(b: BookingDetail): boolean {
  const until = b.cancellation_policy.free_until
  return b.status === 'confirmed' && !!until && new Date(until).getTime() > Date.now()
}

/** Mounted only while open, so each opening starts from the booking's current dates. */
export function ChangeDatesDialog({ b, onClose }: { b: BookingDetail; onClose: () => void }) {
  const qc = useQueryClient()
  const [dates, setDates] = useState({ check_in: b.check_in, check_out: b.check_out })
  const [busy, setBusy] = useState(false)
  const unchanged = dates.check_in === b.check_in && dates.check_out === b.check_out
  const preview = useQuery({
    queryKey: ['change-preview', b.code, dates],
    queryFn: () =>
      apiFetch<ChangePreview>(`/api/v1/bookings/${b.code}/change-preview`, {
        method: 'POST',
        body: dates,
      }),
    enabled: !unchanged,
    retry: false,
  })

  const confirm = async () => {
    setBusy(true)
    try {
      const res = await apiFetch<ChangePreview>(`/api/v1/bookings/${b.code}/change-dates`, {
        method: 'POST',
        body: dates,
      })
      toast.success(
        res.refund_amount
          ? `Dates changed. ${formatINR(res.refund_amount)} will be refunded.`
          : 'Dates changed.',
      )
      void qc.invalidateQueries({ queryKey: ['booking'] })
      void qc.invalidateQueries({ queryKey: ['my-bookings'] })
      onClose()
    } catch (e) {
      toast.error(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }

  const p = preview.data
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Change dates</DialogTitle>
          <DialogDescription>
            Same rooms and rate plan. Free while your free-cancellation window is open.
          </DialogDescription>
        </DialogHeader>
        <div className="rounded-xl border">
          <DateRangeField
            checkIn={dates.check_in}
            checkOut={dates.check_out}
            onChange={(check_in, check_out) => setDates({ check_in, check_out })}
          />
        </div>
        <div className="min-h-16 text-sm" aria-live="polite">
          {unchanged ? (
            <p className="text-muted-foreground">Pick new dates to see the price.</p>
          ) : preview.isPending ? (
            <Loader2 className="text-muted-foreground mx-auto size-5 animate-spin" />
          ) : preview.error ? (
            <p className="text-destructive" role="alert">
              {errorMessage(preview.error)}
            </p>
          ) : p ? (
            <dl className="grid gap-1.5">
              <div className="flex justify-between">
                <dt className="text-muted-foreground">Current total</dt>
                <dd className="tabular-nums">{formatINR(p.old_total)}</dd>
              </div>
              <div className="flex justify-between font-semibold">
                <dt>
                  New total · {p.nights} night{p.nights === 1 ? '' : 's'}
                </dt>
                <dd className="tabular-nums">{formatINR(p.new_total)}</dd>
              </div>
              {p.refund_amount ? (
                <div className="text-success flex justify-between">
                  <dt>Refunded to you</dt>
                  <dd className="tabular-nums">{formatINR(p.refund_amount)}</dd>
                </div>
              ) : null}
              {p.due_at_hotel ? (
                <div className="text-warning flex justify-between">
                  <dt>Due at hotel</dt>
                  <dd className="tabular-nums">{formatINR(p.due_at_hotel)}</dd>
                </div>
              ) : null}
            </dl>
          ) : null}
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            Keep current dates
          </Button>
          <Button disabled={!p || busy} onClick={() => void confirm()}>
            {busy ? <Loader2 className="animate-spin" /> : null} Confirm new dates
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
