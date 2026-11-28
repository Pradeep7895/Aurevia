import { addDays } from 'date-fns'
import { create } from 'zustand'

import type { Party } from '@/features/hotels/types'
import { toISODate } from '@/lib/format'

export interface Destination {
  label: string
  lat?: number
  lng?: number
  nearMe?: boolean
}

interface TripState {
  destination: Destination | null
  checkIn: string
  checkOut: string
  rooms: Party[]
  setDestination: (d: Destination | null) => void
  setDates: (checkIn: string, checkOut: string) => void
  setRooms: (rooms: Party[]) => void
}

const KEY = 'hms-trip'

function defaults() {
  const ci = addDays(new Date(), 1)
  return { checkIn: toISODate(ci), checkOut: toISODate(addDays(ci, 1)) }
}

function load(): Partial<TripState> {
  try {
    const raw = sessionStorage.getItem(KEY)
    if (!raw) return {}
    const data = JSON.parse(raw) as Partial<TripState>
    // drop stale dates
    if (data.checkIn && data.checkIn < toISODate(new Date())) {
      delete data.checkIn
      delete data.checkOut
    }
    return data
  } catch {
    return {}
  }
}

function save(state: TripState) {
  try {
    sessionStorage.setItem(
      KEY,
      JSON.stringify({
        destination: state.destination,
        checkIn: state.checkIn,
        checkOut: state.checkOut,
        rooms: state.rooms,
      }),
    )
  } catch {
    /* storage unavailable */
  }
}

export const useTripStore = create<TripState>((set, get) => ({
  destination: null,
  ...defaults(),
  rooms: [{ adults: 2, children: [] }],
  ...load(),
  setDestination: (destination) => {
    set({ destination })
    save(get())
  },
  setDates: (checkIn, checkOut) => {
    set({ checkIn, checkOut })
    save(get())
  },
  setRooms: (rooms) => {
    set({ rooms })
    save(get())
  },
}))

/** Compact URL form: "2:4.9|2" = room 1 with 2 adults + kids aged 4 and 9, room 2 with 2 adults. */
export function encodeRooms(rooms: Party[]): string {
  return rooms
    .map((r) => (r.children.length ? `${r.adults}:${r.children.join('.')}` : `${r.adults}`))
    .join('|')
}

export function decodeRooms(raw: string | null): Party[] {
  if (!raw) return [{ adults: 2, children: [] }]
  const rooms = raw
    .split('|')
    .slice(0, 5)
    .map((part) => {
      const [a, kids] = part.split(':')
      const adults = Math.min(12, Math.max(1, Number(a) || 2))
      const children = kids
        ? kids
            .split('.')
            .map((k) => Math.min(17, Math.max(0, Number(k) || 0)))
            .slice(0, 8)
        : []
      return { adults, children }
    })
  return rooms.length ? rooms : [{ adults: 2, children: [] }]
}

export function guestsLabel(rooms: Party[]): string {
  const adults = rooms.reduce((s, r) => s + r.adults, 0)
  const kids = rooms.reduce((s, r) => s + r.children.length, 0)
  const parts = [`${adults} adult${adults === 1 ? '' : 's'}`]
  if (kids) parts.push(`${kids} child${kids === 1 ? '' : 'ren'}`)
  parts.push(`${rooms.length} room${rooms.length === 1 ? '' : 's'}`)
  return parts.join(' · ')
}
