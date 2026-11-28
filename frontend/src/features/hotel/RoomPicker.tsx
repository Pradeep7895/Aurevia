import { BedDouble, Check, Maximize2, Users } from 'lucide-react'

import { Badge } from '@/components/ui/badge'
import type {
  Availability,
  Party,
  RoomSelection,
  RoomTypeAvailability,
} from '@/features/hotels/types'
import { formatINR, MEAL_LABEL, titleCase } from '@/lib/format'
import { cn } from '@/lib/utils'

function partyLabel(p: Party) {
  return `${p.adults} adult${p.adults === 1 ? '' : 's'}${p.children.length ? `, ${p.children.length} child${p.children.length === 1 ? '' : 'ren'}` : ''}`
}

function PriceCell({
  price,
  selected,
  disabled,
  onClick,
  label,
}: {
  price: number
  selected: boolean
  disabled: boolean
  onClick: () => void
  label: string
}) {
  return (
    <button
      type="button"
      disabled={disabled}
      onClick={onClick}
      aria-pressed={selected}
      aria-label={label}
      className={cn(
        'flex w-full items-center justify-center gap-1 rounded-lg border px-2 py-2 text-sm font-bold tabular-nums transition-colors',
        selected
          ? 'border-primary bg-primary text-primary-foreground'
          : 'hover:border-primary hover:bg-primary/5',
        disabled && 'pointer-events-none opacity-40',
      )}
    >
      {selected ? <Check className="size-3.5" /> : null}
      {formatINR(price)}
    </button>
  )
}

function RoomTypeCard({
  rt,
  slot,
  selection,
  nights,
  onSelect,
}: {
  rt: RoomTypeAvailability
  slot: number
  selection: RoomSelection | null
  nights: number
  onSelect: (sel: { room_type_id: string; rate_plan_id: string; floor_band: string | null }) => void
}) {
  const fits = rt.fits[slot] ?? true
  const soldOut = rt.available === 0
  const plans = rt.bands[0]?.plans ?? []
  // "no preference" = cheapest band with rooms, priced at that band
  const cheapestBand = [...rt.bands]
    .filter((b) => b.available > 0)
    .sort((a, b) => a.multiplier_pct - b.multiplier_pct)[0]
  const isSel = (bandCode: string | null, planId: string) =>
    selection?.room_type_id === rt.room_type_id &&
    selection.rate_plan_id === planId &&
    selection.floor_band === bandCode

  return (
    <article
      className={cn(
        'bg-card overflow-hidden rounded-2xl border',
        (!fits || soldOut) && 'opacity-70',
      )}
    >
      <div className="grid gap-4 p-4 sm:grid-cols-[180px_1fr] sm:p-5">
        <div className="bg-muted aspect-[4/3] overflow-hidden rounded-xl">
          {rt.photos[0] ? (
            <img
              src={rt.photos[0]}
              alt={rt.name}
              loading="lazy"
              className="size-full object-cover"
            />
          ) : null}
        </div>
        <div>
          <div className="flex flex-wrap items-start justify-between gap-2">
            <h3 className="text-lg font-bold tracking-tight">{rt.name}</h3>
            {soldOut ? (
              <Badge variant="destructive">Sold out</Badge>
            ) : rt.available <= 3 ? (
              <Badge variant="warning">Only {rt.available} left</Badge>
            ) : null}
          </div>
          <div className="text-muted-foreground mt-1 flex flex-wrap gap-x-4 gap-y-1 text-sm">
            <span className="flex items-center gap-1">
              <Users className="size-3.5" /> Up to {rt.max_adults} adults + {rt.max_children} child
              {rt.max_children === 1 ? '' : 'ren'}
            </span>
            <span className="flex items-center gap-1">
              <BedDouble className="size-3.5" /> {titleCase(rt.bed_type)} bed
            </span>
            {rt.size_sqft ? (
              <span className="flex items-center gap-1">
                <Maximize2 className="size-3.5" /> {rt.size_sqft} sq ft
              </span>
            ) : null}
          </div>
          <div className="mt-2 flex flex-wrap gap-1.5">
            {rt.amenities.slice(0, 6).map((a) => (
              <Badge key={a.code} variant="outline">
                {a.name}
              </Badge>
            ))}
          </div>
          {!fits ? (
            <p className="text-destructive mt-2 text-sm font-medium">
              Doesn’t fit this room’s guests.
            </p>
          ) : rt.extra_beds_needed ? (
            <p className="text-muted-foreground mt-2 text-xs">
              Includes {rt.extra_beds_needed} extra bed.
            </p>
          ) : null}
          {rt.restriction ? (
            <p className="text-destructive mt-2 text-sm">{rt.restriction}</p>
          ) : null}
        </div>
      </div>
      {!soldOut && fits && !rt.restriction ? (
        <div className="overflow-x-auto border-t">
          <table className="w-full min-w-[560px] text-sm">
            <caption className="sr-only">
              Prices for {rt.name} by floor and meal plan, total for {nights} nights
            </caption>
            <thead>
              <tr className="text-muted-foreground text-left text-xs">
                <th className="px-4 py-2 font-semibold">Floor</th>
                {plans.map((p) => (
                  <th key={p.rate_plan_id} className="px-2 py-2 font-semibold">
                    <div className="text-foreground">{MEAL_LABEL[p.meal_plan] ?? p.name}</div>
                    <div className={p.refundable ? 'text-success' : ''}>
                      {p.refundable ? p.policy : 'Non-refundable'}
                    </div>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {cheapestBand ? (
                <tr className="border-t">
                  <th scope="row" className="px-4 py-2 text-left font-medium">
                    No preference
                    <div className="text-muted-foreground text-xs font-normal">
                      Best available floor
                    </div>
                  </th>
                  {cheapestBand.plans.map((p) => (
                    <td key={p.rate_plan_id} className="px-2 py-2">
                      <PriceCell
                        price={p.total}
                        selected={isSel(null, p.rate_plan_id)}
                        disabled={false}
                        label={`${rt.name}, any floor, ${p.name}, ${formatINR(p.total)}`}
                        onClick={() =>
                          onSelect({
                            room_type_id: rt.room_type_id,
                            rate_plan_id: p.rate_plan_id,
                            floor_band: null,
                          })
                        }
                      />
                    </td>
                  ))}
                </tr>
              ) : null}
              {rt.bands.map((b) => (
                <tr key={b.code} className="border-t">
                  <th scope="row" className="px-4 py-2 text-left font-medium">
                    {b.label}
                    <div className="text-muted-foreground text-xs font-normal">
                      Guaranteed · {b.available ? `${b.available} free` : 'full'}
                      {b.multiplier_pct > 100 ? ` · +${b.multiplier_pct - 100}%` : ''}
                    </div>
                  </th>
                  {b.plans.map((p) => (
                    <td key={p.rate_plan_id} className="px-2 py-2">
                      <PriceCell
                        price={p.total}
                        selected={isSel(b.code, p.rate_plan_id)}
                        disabled={b.available === 0}
                        label={`${rt.name}, ${b.label}, ${p.name}, ${formatINR(p.total)}`}
                        onClick={() =>
                          onSelect({
                            room_type_id: rt.room_type_id,
                            rate_plan_id: p.rate_plan_id,
                            floor_band: b.code,
                          })
                        }
                      />
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
          <p className="text-muted-foreground px-4 pb-3 text-xs">
            Totals for {nights} night{nights === 1 ? '' : 's'}, before taxes.
          </p>
        </div>
      ) : null}
    </article>
  )
}

export function RoomPicker({
  availability,
  rooms,
  slot,
  setSlot,
  selections,
  onSelect,
  onUseSuggestion,
}: {
  availability: Availability
  rooms: Party[]
  slot: number
  setSlot: (i: number) => void
  selections: (RoomSelection | null)[]
  onSelect: (
    slot: number,
    sel: { room_type_id: string; rate_plan_id: string; floor_band: string | null },
  ) => void
  onUseSuggestion: (s: Availability['suggestions'][number]) => void
}) {
  const anyFits = availability.room_types.some((rt) => (rt.fits[slot] ?? true) && rt.available > 0)
  return (
    <div className="grid gap-4">
      {rooms.length > 1 ? (
        <div role="tablist" aria-label="Rooms" className="flex flex-wrap gap-2">
          {rooms.map((r, i) => (
            <button
              key={i}
              role="tab"
              type="button"
              aria-selected={slot === i}
              onClick={() => setSlot(i)}
              className={cn(
                'rounded-full border px-4 py-2 text-sm font-semibold',
                slot === i ? 'border-primary bg-primary text-primary-foreground' : 'hover:bg-muted',
              )}
            >
              Room {i + 1} · {partyLabel(r)} {selections[i] ? '✓' : ''}
            </button>
          ))}
        </div>
      ) : null}
      {!anyFits && availability.suggestions.length ? (
        <div className="border-primary/30 bg-primary/5 rounded-2xl border p-4">
          <p className="font-semibold">Your group doesn’t fit in one room here. Try:</p>
          <div className="mt-3 grid gap-2 sm:grid-cols-2">
            {availability.suggestions.map((s, i) => (
              <button
                key={i}
                type="button"
                onClick={() => onUseSuggestion(s)}
                className="bg-card hover:border-primary rounded-xl border p-3 text-left text-sm"
              >
                <div className="font-semibold">
                  {s.rooms.map((r) => r.room_type_name).join(' + ')}
                </div>
                <div className="text-muted-foreground text-xs">
                  {s.rooms
                    .map(
                      (r) =>
                        `${r.adults}A${r.children_ages.length ? `+${r.children_ages.length}C` : ''}`,
                    )
                    .join(' / ')}{' '}
                  · from {formatINR(s.nightly_total)}/night
                </div>
              </button>
            ))}
          </div>
        </div>
      ) : null}
      {availability.room_types.map((rt) => (
        <RoomTypeCard
          key={rt.room_type_id}
          rt={rt}
          slot={slot}
          selection={selections[slot] ?? null}
          nights={availability.nights}
          onSelect={(sel) => onSelect(slot, sel)}
        />
      ))}
    </div>
  )
}
