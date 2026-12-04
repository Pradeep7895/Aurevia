import { ArrowLeft, ArrowRightLeft, Ban, LogIn, LogOut, Plus, UserX } from 'lucide-react'
import { useState } from 'react'
import { Link, useParams } from 'react-router'
import { toast } from 'sonner'

import { Field } from '@/components/form'
import { RiskBadge } from '@/components/risk-badge'
import { ErrorState, StatusBadge } from '@/components/states'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import { Textarea } from '@/components/ui/textarea'
import { PriceLines, useBooking } from '@/features/booking/BookingDetailPage'
import { dateTime, formatINR, longDate, MEAL_LABEL, STATUS_LABEL, titleCase } from '@/lib/format'
import { rupeesToPaise, useApiAction, useApiQuery } from '@/lib/hooks'

type DialogKind = 'checkin' | 'charge' | 'checkout' | 'move' | 'cancel' | null

export function BookingDeskPage() {
  const { code = '' } = useParams()
  const { data: b, isPending, error, refetch } = useBooking(code, '/api/v1/hotel/bookings')
  const [dialog, setDialog] = useState<DialogKind>(null)
  const [idType, setIdType] = useState('aadhaar')
  const [last4, setLast4] = useState('')
  const [collect, setCollect] = useState('')
  const [method, setMethod] = useState('upi')
  const [chargeDesc, setChargeDesc] = useState('')
  const [chargeAmt, setChargeAmt] = useState('')
  const [moveBr, setMoveBr] = useState('')
  const [moveRoom, setMoveRoom] = useState('')
  const [reason, setReason] = useState('')
  const invalidate = [['booking'], ['hotel-today'], ['hotel-bookings'], ['room-grid']]
  const close = () => setDialog(null)

  const options = useApiQuery<
    Record<string, { room_id: string; room_number: string; floor: number }[]>
  >(
    ['room-options', code],
    dialog === 'move' ? `/api/v1/hotel/bookings/${code}/room-options` : null,
  )
  const act = useApiAction<{ path: string; body?: unknown; msg: string }>(
    ({ path, body }) => ({ path: `/api/v1/hotel/bookings/${code}/${path}`, body }),
    {
      invalidate,
    },
  )
  const run = (path: string, body: unknown, msg: string) =>
    act.mutate(
      { path, body, msg },
      {
        onSuccess: () => {
          close()
          void refetch()
          toast.success(msg)
        },
      },
    )

  if (isPending) return <Skeleton className="h-96" />
  if (error || !b) return <ErrorState error={error} onRetry={() => void refetch()} />

  const balance = b.total + b.extra_charges - b.amount_paid

  return (
    <>
      <Link
        to="/hotel/bookings"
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
          </div>
          <h1 className="mt-1 text-2xl font-bold tracking-tight">{b.guest_details.name}</h1>
          <p className="text-muted-foreground text-sm">
            {b.guest_details.phone} · {b.guest_details.email}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {b.status === 'confirmed' ? (
            <>
              <Button
                onClick={() => {
                  setCollect(balance > 0 ? String(balance / 100) : '')
                  setDialog('checkin')
                }}
              >
                <LogIn /> Check in
              </Button>
              <Button variant="outline" onClick={() => setDialog('move')}>
                <ArrowRightLeft /> Move room
              </Button>
              <Button
                variant="outline"
                onClick={() => run('no-show', undefined, 'Marked as no-show')}
              >
                <UserX /> No-show
              </Button>
              <Button
                variant="outline"
                className="text-destructive"
                onClick={() => setDialog('cancel')}
              >
                <Ban /> Request cancellation
              </Button>
            </>
          ) : null}
          {b.status === 'checked_in' ? (
            <>
              <Button
                onClick={() => {
                  setCollect(balance > 0 ? String(balance / 100) : '')
                  setDialog('checkout')
                }}
              >
                <LogOut /> Check out
              </Button>
              <Button variant="outline" onClick={() => setDialog('charge')}>
                <Plus /> Add charge
              </Button>
              <Button variant="outline" onClick={() => setDialog('move')}>
                <ArrowRightLeft /> Move room
              </Button>
            </>
          ) : null}
        </div>
      </div>
      <div className="grid gap-6 lg:grid-cols-[1fr_340px]">
        <div className="grid content-start gap-6">
          <Card>
            <CardContent className="grid gap-4 pt-6 text-sm sm:grid-cols-3">
              <div>
                <div className="text-muted-foreground text-xs font-semibold uppercase">
                  Check-in
                </div>
                <div className="font-semibold">{longDate(b.check_in)}</div>
              </div>
              <div>
                <div className="text-muted-foreground text-xs font-semibold uppercase">
                  Check-out
                </div>
                <div className="font-semibold">{longDate(b.check_out)}</div>
              </div>
              <div>
                <div className="text-muted-foreground text-xs font-semibold uppercase">Guests</div>
                <div className="font-semibold">
                  {b.adults} adults{b.children ? `, ${b.children} children` : ''}
                </div>
              </div>
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>Rooms</CardTitle>
            </CardHeader>
            <CardContent className="grid gap-3">
              {b.rooms.map((r) => (
                <div key={r.id} className="rounded-xl border p-3 text-sm">
                  <div className="flex justify-between gap-2 font-semibold">
                    <span>{r.room_type_name}</span>
                    <span className="text-primary">
                      {r.room_number ? `Room ${r.room_number} · floor ${r.floor}` : 'Not assigned'}
                    </span>
                  </div>
                  <div className="text-muted-foreground mt-1">
                    {MEAL_LABEL[r.meal_plan ?? '']} ·{' '}
                    {r.floor_guaranteed
                      ? `${titleCase(r.floor_band ?? '')} floors guaranteed`
                      : 'Any floor'}{' '}
                    · {r.adults} adults
                    {r.children_ages.length ? `, kids ${r.children_ages.join(', ')}` : ''}
                    {r.extra_beds ? ` · ${r.extra_beds} extra bed` : ''}
                  </div>
                </div>
              ))}
              {b.special_requests || b.request_tags.length ? (
                <div className="bg-warning/10 rounded-lg p-3 text-sm">
                  <span className="font-semibold">Requests: </span>
                  {[...b.request_tags, b.special_requests].filter(Boolean).join(' · ')}
                </div>
              ) : null}
              {b.id_verification ? (
                <p className="text-muted-foreground text-xs">
                  ID verified: {titleCase(b.id_verification.id_type)} ending{' '}
                  {b.id_verification.id_last4}
                </p>
              ) : null}
            </CardContent>
          </Card>
          {b.folio.length ? (
            <Card>
              <CardHeader>
                <CardTitle>Folio</CardTitle>
              </CardHeader>
              <CardContent className="grid gap-1 text-sm">
                {b.folio.map((f, i) => (
                  <div key={i} className="flex justify-between">
                    <span>
                      {f.description}{' '}
                      <span className="text-muted-foreground text-xs">· {dateTime(f.at)}</span>
                    </span>
                    <span className="tabular-nums">{formatINR(f.amount)}</span>
                  </div>
                ))}
              </CardContent>
            </Card>
          ) : null}
          <Card>
            <CardHeader>
              <CardTitle>History</CardTitle>
            </CardHeader>
            <CardContent className="grid gap-2 text-sm">
              {b.events.map((e, i) => (
                <div key={i} className="flex justify-between gap-3">
                  <span>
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
            <CardTitle>Payment</CardTitle>
          </CardHeader>
          <CardContent>
            <PriceLines b={b} />
          </CardContent>
        </Card>
      </div>

      <Dialog
        open={dialog === 'checkin' || dialog === 'checkout'}
        onOpenChange={(o) => !o && close()}
      >
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{dialog === 'checkin' ? 'Check in guest' : 'Check out guest'}</DialogTitle>
          </DialogHeader>
          <div className="grid gap-4">
            {dialog === 'checkin' ? (
              <div className="grid grid-cols-2 gap-3">
                <Field label="ID type" htmlFor="id_type">
                  <Select value={idType} onValueChange={setIdType}>
                    <SelectTrigger id="id_type" className="h-10 w-full">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent position="popper" align="start">
                      {['aadhaar', 'passport', 'driving_licence', 'voter_id', 'pan', 'other'].map(
                        (t) => (
                          <SelectItem key={t} value={t}>
                            {titleCase(t)}
                          </SelectItem>
                        ),
                      )}
                    </SelectContent>
                  </Select>
                </Field>
                <Field
                  label="Last 4 characters"
                  htmlFor="last4"
                  hint="We never store full ID numbers"
                >
                  <Input
                    id="last4"
                    maxLength={4}
                    value={last4}
                    onChange={(e) => setLast4(e.target.value.toUpperCase())}
                  />
                </Field>
              </div>
            ) : null}
            <p className="text-sm">
              Balance due: <strong>{formatINR(Math.max(0, balance))}</strong>
            </p>
            <div className="grid grid-cols-2 gap-3">
              <Field label="Collect now (₹)" htmlFor="collect">
                <Input
                  id="collect"
                  inputMode="decimal"
                  value={collect}
                  onChange={(e) => setCollect(e.target.value.replace(/[^\d.]/g, ''))}
                />
              </Field>
              <Field label="Method" htmlFor="method">
                <Select value={method} onValueChange={setMethod}>
                  <SelectTrigger id="method" className="h-10 w-full">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent position="popper" align="start">
                    {['upi', 'card', 'cash', 'other'].map((m) => (
                      <SelectItem key={m} value={m}>
                        {titleCase(m)}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </Field>
            </div>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={close}>
              Cancel
            </Button>
            <Button
              disabled={act.isPending || (dialog === 'checkin' && last4.length !== 4)}
              onClick={() =>
                dialog === 'checkin'
                  ? run(
                      'check-in',
                      {
                        id_type: idType,
                        id_last4: last4,
                        collect_amount: collect ? rupeesToPaise(collect) : 0,
                        payment_method: collect ? method : null,
                      },
                      'Guest checked in',
                    )
                  : run(
                      'check-out',
                      {
                        collect_amount: collect ? rupeesToPaise(collect) : 0,
                        payment_method: collect ? method : null,
                      },
                      'Guest checked out',
                    )
              }
            >
              Confirm
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={dialog === 'charge'} onOpenChange={(o) => !o && close()}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Add a charge</DialogTitle>
          </DialogHeader>
          <div className="grid gap-3">
            <Field label="Description" htmlFor="desc">
              <Input
                id="desc"
                value={chargeDesc}
                onChange={(e) => setChargeDesc(e.target.value)}
                placeholder="Minibar, laundry…"
              />
            </Field>
            <Field label="Amount (₹)" htmlFor="amt">
              <Input
                id="amt"
                inputMode="decimal"
                value={chargeAmt}
                onChange={(e) => setChargeAmt(e.target.value.replace(/[^\d.]/g, ''))}
              />
            </Field>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={close}>
              Cancel
            </Button>
            <Button
              disabled={!chargeDesc || !chargeAmt || act.isPending}
              onClick={() => {
                run(
                  'charges',
                  { description: chargeDesc, amount: rupeesToPaise(chargeAmt) },
                  'Charge added',
                )
                setChargeDesc('')
                setChargeAmt('')
              }}
            >
              Add
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={dialog === 'move'} onOpenChange={(o) => !o && close()}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Move to another room</DialogTitle>
          </DialogHeader>
          <div className="grid gap-3">
            <Field label="Booked room" htmlFor="br">
              <Select
                value={moveBr || 'none'}
                onValueChange={(val) => {
                  setMoveBr(val === 'none' ? '' : val)
                  setMoveRoom('')
                }}
              >
                <SelectTrigger id="br" className="h-10 w-full">
                  <SelectValue placeholder="Choose…" />
                </SelectTrigger>
                <SelectContent position="popper" align="start">
                  <SelectItem value="none">Choose…</SelectItem>
                  {b.rooms.map((r) => (
                    <SelectItem key={r.id} value={r.id}>
                      {r.room_type_name} · {r.room_number ? `room ${r.room_number}` : 'unassigned'}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </Field>
            <Field label="Move to (same type, free for these dates)" htmlFor="room">
              <Select
                value={moveRoom || 'none'}
                onValueChange={(val) => setMoveRoom(val === 'none' ? '' : val)}
                disabled={!moveBr}
              >
                <SelectTrigger id="room" className="h-10 w-full">
                  <SelectValue placeholder="Choose…" />
                </SelectTrigger>
                <SelectContent position="popper" align="start">
                  <SelectItem value="none">Choose…</SelectItem>
                  {(options.data?.[moveBr] ?? []).map((r) => (
                    <SelectItem key={r.room_id} value={r.room_id}>
                      Room {r.room_number} · floor {r.floor}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </Field>
            <p className="text-muted-foreground text-xs">
              Guests who paid for a floor band can only move to the same or a higher band.
            </p>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={close}>
              Cancel
            </Button>
            <Button
              disabled={!moveBr || !moveRoom || act.isPending}
              onClick={() =>
                run('assign-room', { booking_room_id: moveBr, room_id: moveRoom }, 'Room changed')
              }
            >
              Move
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={dialog === 'cancel'} onOpenChange={(o) => !o && close()}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Request cancellation</DialogTitle>
          </DialogHeader>
          <p className="text-muted-foreground text-sm">
            Bookings are confirmed instantly, so hotel cancellations need admin approval. The guest
            gets a full refund and it counts against your reliability score.
          </p>
          <Textarea
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            placeholder="Why can’t you honour this booking? (min 10 characters)"
            aria-label="Reason"
          />
          <DialogFooter>
            <Button variant="outline" onClick={close}>
              Back
            </Button>
            <Button
              variant="destructive"
              disabled={reason.trim().length < 10 || act.isPending}
              onClick={() => run('request-cancel', { reason }, 'Request sent to admin')}
            >
              Send request
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  )
}
