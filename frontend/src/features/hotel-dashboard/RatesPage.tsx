import { addDays, format, parseISO } from 'date-fns'
import { ChevronLeft, ChevronRight, Pencil } from 'lucide-react'
import { useState } from 'react'

import { PageHeader } from '@/app/DashboardLayout'
import { Field } from '@/components/form'
import { ErrorState } from '@/components/states'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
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
import { formatINR, toISODate } from '@/lib/format'
import { rupeesToPaise, useApiAction, useApiQuery } from '@/lib/hooks'
import { cn } from '@/lib/utils'

interface Cell {
  date: string
  price: number | null
  effective_price: number
  closed: boolean
  min_stay: number | null
  booked: number
  total_rooms: number
}
interface RatesData {
  room_types: { room_type_id: string; name: string; base_price: number; days: Cell[] }[]
}
const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

export function RatesPage() {
  const [start, setStart] = useState(() => toISODate(new Date()))
  const days = 21
  const { data, isPending, error, refetch } = useApiQuery<RatesData>(
    ['rates', start],
    `/api/v1/hotel/rates?start=${start}&days=${days}`,
  )
  const [open, setOpen] = useState(false)
  const [form, setForm] = useState({
    types: [] as string[],
    from: start,
    to: start,
    weekdays: [] as number[],
    price: '',
    resetPrice: false,
    closed: 'keep',
    minStay: '',
  })
  const save = useApiAction<void>(
    () => ({
      path: '/api/v1/hotel/rates',
      method: 'PUT',
      body: {
        room_type_ids: form.types,
        start: form.from,
        end: form.to,
        weekdays: form.weekdays.length ? form.weekdays : null,
        price: form.price && !form.resetPrice ? rupeesToPaise(form.price) : null,
        reset_price: form.resetPrice,
        closed: form.closed === 'keep' ? null : form.closed === 'close',
        min_stay: form.minStay ? Number(form.minStay) : null,
      },
    }),
    {
      success: (r) => `Updated ${(r as { updated: number }).updated} day(s)`,
      invalidate: [['rates']],
    },
  )

  const edit = (typeId?: string, date?: string) => {
    setForm({
      types: typeId ? [typeId] : (data?.room_types.map((t) => t.room_type_id) ?? []),
      from: date ?? start,
      to: date ?? start,
      weekdays: [],
      price: '',
      resetPrice: false,
      closed: 'keep',
      minStay: '',
    })
    setOpen(true)
  }

  return (
    <>
      <PageHeader
        title="Rates & availability"
        description="Set prices per date, close dates, or require a minimum stay. Weekend and season multipliers still apply."
        actions={
          <>
            <Button
              variant="outline"
              size="icon"
              aria-label="Earlier"
              onClick={() => setStart(toISODate(addDays(parseISO(start), -7)))}
            >
              <ChevronLeft />
            </Button>
            <Button
              variant="outline"
              size="icon"
              aria-label="Later"
              onClick={() => setStart(toISODate(addDays(parseISO(start), 7)))}
            >
              <ChevronRight />
            </Button>
            <Button onClick={() => edit()}>
              <Pencil /> Bulk edit
            </Button>
          </>
        }
      />
      {error ? (
        <ErrorState error={error} onRetry={() => void refetch()} />
      ) : isPending || !data ? (
        <Skeleton className="h-96" />
      ) : (
        <div className="bg-card overflow-x-auto rounded-xl border">
          <table className="w-full min-w-[900px] text-xs">
            <thead>
              <tr className="bg-muted/50 border-b">
                <th className="bg-muted/50 sticky left-0 z-10 w-44 px-3 py-2 text-left font-semibold">
                  Room type
                </th>
                {data.room_types[0]?.days.map((c) => (
                  <th
                    key={c.date}
                    className={cn(
                      'px-1 py-2 text-center font-semibold',
                      // Friday and Saturday nights carry the weekend multiplier
                      [5, 6].includes(parseISO(c.date).getDay()) && 'bg-accent/10',
                    )}
                  >
                    <div>{format(parseISO(c.date), 'EEE')}</div>
                    <div className="text-muted-foreground font-normal">
                      {format(parseISO(c.date), 'd MMM')}
                    </div>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {data.room_types.map((rt) => (
                <tr key={rt.room_type_id} className="border-b last:border-0">
                  <th scope="row" className="bg-card sticky left-0 z-10 px-3 py-2 text-left">
                    <div className="text-sm font-semibold">{rt.name}</div>
                    <div className="text-muted-foreground font-normal">
                      Base {formatINR(rt.base_price)}
                    </div>
                  </th>
                  {rt.days.map((c) => (
                    <td key={c.date} className="p-1">
                      <button
                        type="button"
                        onClick={() => edit(rt.room_type_id, c.date)}
                        className={cn(
                          'hover:ring-primary w-full rounded-md border px-1 py-1.5 text-center hover:ring-1',
                          c.closed
                            ? 'bg-destructive/10 border-destructive/30'
                            : c.price
                              ? 'bg-primary/5 border-primary/30'
                              : '',
                        )}
                        aria-label={`${rt.name} ${c.date}: ${c.closed ? 'closed' : formatINR(c.effective_price)}`}
                      >
                        <div className="font-bold tabular-nums">
                          {c.closed ? 'Closed' : formatINR(c.effective_price).replace('₹', '')}
                        </div>
                        <div className="text-muted-foreground">
                          {c.total_rooms - c.booked}/{c.total_rooms}
                          {c.min_stay ? ` · ${c.min_stay}n` : ''}
                        </div>
                      </button>
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
          <p className="text-muted-foreground px-3 py-2 text-xs">
            Each cell: price for that night (₹) and rooms free / total. Highlighted cells have a
            custom price.
          </p>
        </div>
      )}
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="sm:max-w-lg">
          <DialogHeader>
            <DialogTitle>Edit rates</DialogTitle>
          </DialogHeader>
          <div className="grid gap-4">
            <div className="grid gap-2">
              <span className="text-sm font-medium">Room types</span>
              <div className="flex flex-wrap gap-2">
                {data?.room_types.map((t) => (
                  <label
                    key={t.room_type_id}
                    className="flex items-center gap-2 rounded-full border px-3 py-1 text-sm"
                  >
                    <Checkbox
                      checked={form.types.includes(t.room_type_id)}
                      onCheckedChange={(c) =>
                        setForm({
                          ...form,
                          types: c
                            ? [...form.types, t.room_type_id]
                            : form.types.filter((x) => x !== t.room_type_id),
                        })
                      }
                    />
                    {t.name}
                  </label>
                ))}
              </div>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <Field label="From" htmlFor="from">
                <Input
                  id="from"
                  type="date"
                  value={form.from}
                  onChange={(e) => setForm({ ...form, from: e.target.value })}
                />
              </Field>
              <Field label="To (inclusive)" htmlFor="to">
                <Input
                  id="to"
                  type="date"
                  value={form.to}
                  onChange={(e) => setForm({ ...form, to: e.target.value })}
                />
              </Field>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {WEEKDAYS.map((d, i) => (
                <button
                  key={d}
                  type="button"
                  aria-pressed={form.weekdays.includes(i)}
                  onClick={() =>
                    setForm({
                      ...form,
                      weekdays: form.weekdays.includes(i)
                        ? form.weekdays.filter((x) => x !== i)
                        : [...form.weekdays, i],
                    })
                  }
                  className={cn(
                    'rounded-md border px-2.5 py-1 text-xs font-semibold',
                    form.weekdays.includes(i) && 'border-primary bg-primary/10 text-primary',
                  )}
                >
                  {d}
                </button>
              ))}
              <span className="text-muted-foreground self-center text-xs">
                (none selected = every day)
              </span>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <Field label="Price per night (₹)" htmlFor="price">
                <Input
                  id="price"
                  inputMode="decimal"
                  value={form.price}
                  disabled={form.resetPrice}
                  onChange={(e) =>
                    setForm({ ...form, price: e.target.value.replace(/[^\d.]/g, '') })
                  }
                  placeholder="Keep"
                />
              </Field>
              <Field label="Minimum stay (nights)" htmlFor="minstay">
                <Input
                  id="minstay"
                  inputMode="numeric"
                  value={form.minStay}
                  onChange={(e) => setForm({ ...form, minStay: e.target.value.replace(/\D/g, '') })}
                  placeholder="Keep"
                />
              </Field>
            </div>
            <label className="flex items-center gap-2 text-sm">
              <Checkbox
                checked={form.resetPrice}
                onCheckedChange={(c) => setForm({ ...form, resetPrice: !!c })}
              />{' '}
              Reset to base price
            </label>
            <Field label="Availability" htmlFor="closed">
              <Select
                value={form.closed}
                onValueChange={(val) => setForm({ ...form, closed: val })}
              >
                <SelectTrigger id="closed" className="h-10 w-full">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent position="popper" align="start">
                  <SelectItem value="keep">Keep as is</SelectItem>
                  <SelectItem value="open">Open for sale</SelectItem>
                  <SelectItem value="close">Close (stop selling)</SelectItem>
                </SelectContent>
              </Select>
            </Field>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setOpen(false)}>
              Cancel
            </Button>
            <Button
              disabled={!form.types.length || save.isPending}
              onClick={() => save.mutate(undefined, { onSuccess: () => setOpen(false) })}
            >
              Save
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  )
}
