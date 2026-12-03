import { Building2, Landmark, Loader2, LocateFixed, MapPin } from 'lucide-react'
import { useEffect, useId, useRef, useState } from 'react'
import { toast } from 'sonner'

import { usePlaceSuggestions } from '@/features/hotels/api'
import type { Place } from '@/features/hotels/types'
import { cn } from '@/lib/utils'
import { useLocationStore } from '@/stores/location'
import type { Destination } from '@/stores/trip'

const ICON = { city: MapPin, landmark: Landmark, hotel: Building2 }

export function LocationInput({
  value,
  onChange,
  onPickHotel,
  className,
}: {
  value: Destination | null
  onChange: (d: Destination | null) => void
  onPickHotel?: (slug: string) => void
  className?: string
}) {
  const [text, setText] = useState(value?.label ?? '')
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(0)
  const [debounced, setDebounced] = useState(text)
  const listId = useId()
  const inputRef = useRef<HTMLInputElement>(null)
  const { request, status } = useLocationStore()

  const [prevLabel, setPrevLabel] = useState(value?.label)
  if (value?.label !== prevLabel) {
    setPrevLabel(value?.label)
    setText(value?.label ?? '')
  }
  useEffect(() => {
    const t = setTimeout(() => setDebounced(text), 200)
    return () => clearTimeout(t)
  }, [text])

  const { data: places = [], isFetching } = usePlaceSuggestions(value?.nearMe ? '' : debounced)
  const options: (Place | { type: 'near' })[] = [{ type: 'near' }, ...places]

  const choose = async (opt: Place | { type: 'near' }) => {
    setOpen(false)
    if (opt.type === 'near') {
      const coords = await request()
      if (!coords) {
        toast.error(useLocationStore.getState().error ?? 'Location unavailable')
        return
      }
      onChange({ label: 'Near me', lat: coords.lat, lng: coords.lng, nearMe: true })
      return
    }
    if (opt.type === 'hotel' && opt.slug && onPickHotel) {
      onPickHotel(opt.slug)
      return
    }
    onChange({ label: opt.label, lat: opt.lat, lng: opt.lng })
  }

  return (
    <div className={cn('relative', className)}>
      <MapPin className="text-muted-foreground pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2" />
      <input
        ref={inputRef}
        role="combobox"
        aria-expanded={open}
        aria-controls={listId}
        aria-autocomplete="list"
        aria-label="Where are you going?"
        placeholder="City, area, landmark or hotel"
        value={text}
        onChange={(e) => {
          setText(e.target.value)
          setOpen(true)
          setActive(0)
          if (value) onChange(null)
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => setTimeout(() => setOpen(false), 150)}
        onKeyDown={(e) => {
          if (e.key === 'ArrowDown') {
            e.preventDefault()
            setActive((a) => Math.min(a + 1, options.length - 1))
          } else if (e.key === 'ArrowUp') {
            e.preventDefault()
            setActive((a) => Math.max(a - 1, 0))
          } else if (e.key === 'Enter' && open) {
            e.preventDefault()
            const opt = options[active]
            if (opt) void choose(opt)
          } else if (e.key === 'Escape') {
            setOpen(false)
          }
        }}
        className="h-full w-full bg-transparent py-3 pr-9 pl-9 text-sm font-medium outline-none placeholder:font-normal"
      />
      {isFetching || status === 'locating' ? (
        <Loader2 className="text-muted-foreground absolute top-1/2 right-3 size-4 -translate-y-1/2 animate-spin" />
      ) : null}
      {open ? (
        <ul
          id={listId}
          role="listbox"
          className="bg-popover text-popover-foreground border-border/80 absolute top-full left-0 z-50 mt-2 max-h-80 w-full min-w-72 overflow-auto rounded-xl border p-1.5 shadow-xl backdrop-blur-md"
        >
          {options.map((opt, i) => {
            const isNear = opt.type === 'near'
            const Icon = isNear ? LocateFixed : ICON[opt.type]
            return (
              <li
                key={isNear ? 'near' : `${opt.type}-${opt.label}`}
                role="option"
                aria-selected={i === active}
                onMouseDown={(e) => e.preventDefault()}
                onClick={() => void choose(opt)}
                onMouseEnter={() => setActive(i)}
                className={cn(
                  'flex cursor-pointer items-center gap-3 rounded-lg px-3 py-2 transition-colors',
                  i === active ? 'bg-primary/10 text-primary' : 'hover:bg-muted/70 text-foreground',
                )}
              >
                <Icon
                  className={cn(
                    'size-4 shrink-0',
                    isNear || i === active ? 'text-primary' : 'text-muted-foreground',
                  )}
                />
                <span className="min-w-0">
                  <span className="block truncate text-sm font-medium">
                    {isNear ? 'Hotels near me' : opt.label}
                  </span>
                  <span className="text-muted-foreground block truncate text-xs">
                    {isNear ? 'Use your current location' : opt.sublabel}
                  </span>
                </span>
              </li>
            )
          })}
          {debounced.length >= 2 && !isFetching && places.length === 0 ? (
            <li className="text-muted-foreground px-3 py-2 text-xs">
              No matching places. Try a city like Goa, Jaipur or Mumbai.
            </li>
          ) : null}
        </ul>
      ) : null}
    </div>
  )
}
