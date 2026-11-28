import { addDays, format, parseISO } from 'date-fns'
import { ChevronLeft, ChevronRight } from 'lucide-react'
import { useState } from 'react'
import { useNavigate } from 'react-router'

import { PageHeader } from '@/app/DashboardLayout'
import { ErrorState } from '@/components/states'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { toISODate } from '@/lib/format'
import { useApiQuery } from '@/lib/hooks'
import { cn } from '@/lib/utils'

interface Segment {
  code: string | null
  guest: string
  status: string
  start: string
  end: string
}
interface GridRoom {
  id: string
  room_number: string
  floor: number
  room_type: string
  status: string
  housekeeping_status: string
  segments: Segment[]
}

const COLORS: Record<string, string> = {
  confirmed: 'bg-primary text-primary-foreground',
  checked_in: 'bg-info text-white',
  checked_out: 'bg-muted-foreground/40 text-foreground',
  completed: 'bg-muted-foreground/40 text-foreground',
  held: 'bg-warning text-accent-foreground',
}
const DAY_W = 56

export function RoomGridPage() {
  const navigate = useNavigate()
  const [start, setStart] = useState(() => toISODate(new Date()))
  const days = 14
  const { data, isPending, error, refetch } = useApiQuery<{ rooms: GridRoom[] }>(
    ['room-grid', start],
    `/api/v1/hotel/room-grid?start=${start}&days=${days}`,
  )
  const dates = Array.from({ length: days }, (_, i) => addDays(parseISO(start), i))

  return (
    <>
      <PageHeader
        title="Room grid"
        description="Who is in which room, night by night."
        actions={
          <div className="flex items-center gap-2">
            <Button
              variant="outline"
              size="icon"
              aria-label="Previous week"
              onClick={() => setStart(toISODate(addDays(parseISO(start), -7)))}
            >
              <ChevronLeft />
            </Button>
            <Button variant="outline" onClick={() => setStart(toISODate(new Date()))}>
              Today
            </Button>
            <Button
              variant="outline"
              size="icon"
              aria-label="Next week"
              onClick={() => setStart(toISODate(addDays(parseISO(start), 7)))}
            >
              <ChevronRight />
            </Button>
          </div>
        }
      />
      <div className="text-muted-foreground mb-3 flex flex-wrap gap-4 text-xs">
        {[
          ['Confirmed', 'confirmed'],
          ['In house', 'checked_in'],
          ['Held at checkout', 'held'],
          ['Checked out', 'checked_out'],
        ].map(([label, k]) => (
          <span key={k} className="flex items-center gap-1.5">
            <span className={cn('size-3 rounded', COLORS[k!])} /> {label}
          </span>
        ))}
      </div>
      {error ? (
        <ErrorState error={error} onRetry={() => void refetch()} />
      ) : isPending || !data ? (
        <Skeleton className="h-96" />
      ) : (
        <div className="bg-card overflow-x-auto rounded-xl border">
          <div style={{ minWidth: 160 + DAY_W * days }}>
            <div className="bg-muted/50 sticky top-0 flex border-b text-xs font-semibold">
              <div className="bg-muted/50 sticky left-0 z-10 w-40 shrink-0 border-r px-3 py-2">
                Room
              </div>
              {dates.map((d) => (
                <div
                  key={d.toISOString()}
                  style={{ width: DAY_W }}
                  className={cn(
                    'shrink-0 border-r px-1 py-2 text-center',
                    [0, 6].includes(d.getDay()) && 'bg-accent/10',
                  )}
                >
                  <div>{format(d, 'EEE')}</div>
                  <div className="text-muted-foreground font-normal">{format(d, 'd MMM')}</div>
                </div>
              ))}
            </div>
            {data.rooms.map((room) => (
              <div key={room.id} className="relative flex h-11 border-b last:border-0">
                <div className="bg-card sticky left-0 z-10 flex w-40 shrink-0 flex-col justify-center border-r px-3">
                  <span className="text-sm font-semibold">
                    {room.room_number}
                    {room.housekeeping_status === 'dirty' ? (
                      <span className="text-warning ml-1 text-xs">● dirty</span>
                    ) : null}
                    {room.status !== 'active' ? (
                      <span className="text-destructive ml-1 text-xs">{room.status}</span>
                    ) : null}
                  </span>
                  <span className="text-muted-foreground truncate text-xs">{room.room_type}</span>
                </div>
                <div className="relative flex-1">
                  {dates.map((_d, i) => (
                    <div
                      key={i}
                      style={{ left: i * DAY_W, width: DAY_W }}
                      className="absolute inset-y-0 border-r"
                    />
                  ))}
                  {room.segments.map((s, i) => {
                    const offset =
                      (parseISO(s.start).getTime() - parseISO(start).getTime()) / 86_400_000
                    const len =
                      (parseISO(s.end).getTime() - parseISO(s.start).getTime()) / 86_400_000
                    return (
                      <button
                        key={i}
                        type="button"
                        disabled={!s.code}
                        onClick={() => s.code && navigate(`/hotel/bookings/${s.code}`)}
                        title={`${s.guest}${s.code ? ` · ${s.code}` : ''}`}
                        style={{ left: offset * DAY_W + 2, width: Math.max(len * DAY_W - 4, 8) }}
                        className={cn(
                          'absolute top-1.5 bottom-1.5 truncate rounded-md px-2 text-left text-xs font-semibold shadow-sm',
                          COLORS[s.status] ?? 'bg-muted',
                        )}
                      >
                        {s.guest}
                      </button>
                    )
                  })}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </>
  )
}
