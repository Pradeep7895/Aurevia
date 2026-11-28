import { addDays, format, parseISO } from 'date-fns'
import { CalendarDays } from 'lucide-react'
import { useState } from 'react'
import type { DateRange } from 'react-day-picker'

import { Calendar } from '@/components/ui/calendar'
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover'
import { nightsBetween, toISODate } from '@/lib/format'
import { cn } from '@/lib/utils'

export function DateRangeField({
  checkIn,
  checkOut,
  onChange,
  className,
}: {
  checkIn: string
  checkOut: string
  onChange: (checkIn: string, checkOut: string) => void
  className?: string
}) {
  const [open, setOpen] = useState(false)
  const [range, setRange] = useState<DateRange | undefined>({
    from: parseISO(checkIn),
    to: parseISO(checkOut),
  })
  const nights = nightsBetween(checkIn, checkOut)
  const today = new Date()

  return (
    <Popover
      open={open}
      onOpenChange={(o) => {
        setOpen(o)
        if (o) setRange({ from: parseISO(checkIn), to: parseISO(checkOut) })
      }}
    >
      <PopoverTrigger asChild>
        <button
          type="button"
          className={cn('flex h-full w-full items-center gap-3 px-3 py-3 text-left', className)}
          aria-label="Choose dates"
        >
          <CalendarDays className="text-muted-foreground size-4 shrink-0" />
          <span className="min-w-0">
            <span className="block truncate text-sm font-medium">
              {format(parseISO(checkIn), 'EEE d MMM')} – {format(parseISO(checkOut), 'EEE d MMM')}
            </span>
            <span className="text-muted-foreground block text-xs">
              {nights} night{nights === 1 ? '' : 's'}
            </span>
          </span>
        </button>
      </PopoverTrigger>
      <PopoverContent className="w-auto p-0" align="start">
        <Calendar
          mode="range"
          numberOfMonths={2}
          selected={range}
          defaultMonth={range?.from}
          disabled={{ before: today }}
          onSelect={(r) => {
            setRange(r)
            if (r?.from && r.to && r.to > r.from) {
              const max = addDays(r.from, 30)
              const to = r.to > max ? max : r.to
              onChange(toISODate(r.from), toISODate(to))
              setOpen(false)
            }
          }}
        />
        <p className="text-muted-foreground border-t px-4 py-2 text-xs">
          Select check-in, then check-out (up to 30 nights).
        </p>
      </PopoverContent>
    </Popover>
  )
}
