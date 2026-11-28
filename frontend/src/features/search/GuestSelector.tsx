import { Baby, Briefcase, Heart, Minus, Plus, User, Users, UsersRound } from 'lucide-react'
import { useState } from 'react'

import { Button } from '@/components/ui/button'
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import type { Party } from '@/features/hotels/types'
import { cn } from '@/lib/utils'
import { guestsLabel } from '@/stores/trip'

const PRESETS: { key: string; label: string; icon: typeof User; rooms: Party[] }[] = [
  { key: 'solo', label: 'Solo', icon: User, rooms: [{ adults: 1, children: [] }] },
  { key: 'couple', label: 'Couple', icon: Heart, rooms: [{ adults: 2, children: [] }] },
  { key: 'couple1', label: 'Couple + child', icon: Baby, rooms: [{ adults: 2, children: [5] }] },
  { key: 'family', label: 'Family', icon: Users, rooms: [{ adults: 2, children: [5, 9] }] },
  {
    key: 'group',
    label: 'Friends',
    icon: UsersRound,
    rooms: [
      { adults: 2, children: [] },
      { adults: 2, children: [] },
    ],
  },
  { key: 'business', label: 'Business', icon: Briefcase, rooms: [{ adults: 1, children: [] }] },
]

function Stepper({
  label,
  hint,
  value,
  min,
  max,
  onChange,
}: {
  label: string
  hint?: string
  value: number
  min: number
  max: number
  onChange: (v: number) => void
}) {
  return (
    <div className="flex items-center justify-between gap-4 py-2">
      <div>
        <div className="text-sm font-medium">{label}</div>
        {hint ? <div className="text-muted-foreground text-xs">{hint}</div> : null}
      </div>
      <div className="flex items-center gap-2">
        <Button
          type="button"
          variant="outline"
          size="icon"
          className="size-8 rounded-full"
          disabled={value <= min}
          onClick={() => onChange(value - 1)}
          aria-label={`Fewer ${label.toLowerCase()}`}
        >
          <Minus />
        </Button>
        <span className="w-6 text-center text-sm font-semibold tabular-nums" aria-live="polite">
          {value}
        </span>
        <Button
          type="button"
          variant="outline"
          size="icon"
          className="size-8 rounded-full"
          disabled={value >= max}
          onClick={() => onChange(value + 1)}
          aria-label={`More ${label.toLowerCase()}`}
        >
          <Plus />
        </Button>
      </div>
    </div>
  )
}

export function GuestEditor({
  rooms,
  onChange,
}: {
  rooms: Party[]
  onChange: (r: Party[]) => void
}) {
  const update = (i: number, patch: Partial<Party>) =>
    onChange(rooms.map((r, j) => (i === j ? { ...r, ...patch } : r)))

  return (
    <div className="grid gap-4">
      <div className="grid grid-cols-3 gap-2">
        {PRESETS.map(({ key, label, icon: Icon, rooms: preset }) => {
          const active = JSON.stringify(preset) === JSON.stringify(rooms)
          return (
            <button
              key={key}
              type="button"
              onClick={() => onChange(preset)}
              aria-pressed={active}
              className={cn(
                'flex flex-col items-center gap-1 rounded-lg border px-2 py-2 text-xs font-medium transition-colors',
                active ? 'border-primary bg-primary/5 text-primary' : 'hover:bg-muted',
              )}
            >
              <Icon className="size-4" />
              {label}
            </button>
          )
        })}
      </div>
      <div className="grid max-h-80 gap-3 overflow-auto">
        {rooms.map((room, i) => (
          <div key={i} className="rounded-lg border p-3">
            <div className="mb-1 flex items-center justify-between">
              <span className="text-xs font-semibold tracking-wide uppercase">Room {i + 1}</span>
              {rooms.length > 1 ? (
                <button
                  type="button"
                  className="text-destructive text-xs font-medium"
                  onClick={() => onChange(rooms.filter((_, j) => j !== i))}
                >
                  Remove
                </button>
              ) : null}
            </div>
            <Stepper
              label="Adults"
              hint="Age 12+"
              value={room.adults}
              min={1}
              max={6}
              onChange={(v) => update(i, { adults: v })}
            />
            <Stepper
              label="Children"
              hint="Age 0–11"
              value={room.children.length}
              min={0}
              max={4}
              onChange={(v) =>
                update(i, {
                  children:
                    v > room.children.length ? [...room.children, 5] : room.children.slice(0, v),
                })
              }
            />
            {room.children.length ? (
              <div className="mt-1 grid grid-cols-2 gap-2">
                {room.children.map((age, k) => (
                  <div key={k} className="grid gap-1 text-xs">
                    <span className="text-muted-foreground font-medium">Child {k + 1} age</span>
                    <Select
                      value={String(age)}
                      onValueChange={(val) =>
                        update(i, {
                          children: room.children.map((a, j) =>
                            j === k ? Number(val) : a,
                          ),
                        })
                      }
                    >
                      <SelectTrigger className="h-8.5 w-full text-xs">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent position="popper" align="start" className="max-h-48">
                        {Array.from({ length: 18 }).map((_, n) => (
                          <SelectItem key={n} value={String(n)}>
                            {n === 0 ? 'Under 1' : `${n} year${n === 1 ? '' : 's'}`}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  </div>
                ))}
              </div>
            ) : null}
          </div>
        ))}
      </div>
      {rooms.length < 5 ? (
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={() => onChange([...rooms, { adults: 2, children: [] }])}
        >
          <Plus /> Add a room
        </Button>
      ) : null}
      <p className="text-muted-foreground text-xs">
        Children’s ages decide pricing: under 6 usually stay free, 12+ count as adults.
      </p>
    </div>
  )
}

export function GuestSelector({
  rooms,
  onChange,
  className,
}: {
  rooms: Party[]
  onChange: (r: Party[]) => void
  className?: string
}) {
  const [open, setOpen] = useState(false)
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <button
          type="button"
          className={cn('flex h-full w-full items-center gap-3 px-3 py-3 text-left', className)}
          aria-label="Choose guests and rooms"
        >
          <Users className="text-muted-foreground size-4 shrink-0" />
          <span className="min-w-0">
            <span className="block truncate text-sm font-medium">{guestsLabel(rooms)}</span>
            <span className="text-muted-foreground block text-xs">Guests & rooms</span>
          </span>
        </button>
      </PopoverTrigger>
      <PopoverContent className="w-80" align="end">
        <GuestEditor rooms={rooms} onChange={onChange} />
        <Button className="mt-4 w-full" onClick={() => setOpen(false)}>
          Done
        </Button>
      </PopoverContent>
    </Popover>
  )
}
