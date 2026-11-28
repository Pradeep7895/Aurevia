import { afterEach, describe, expect, it } from 'vitest'

import { decodeRooms, encodeRooms, guestsLabel, useTripStore } from '@/stores/trip'

describe('trip store and URL serialization', () => {
  afterEach(() => {
    sessionStorage.clear()
  })

  it('encodes and decodes multi-room parties with children ages', () => {
    const rooms = [
      { adults: 2, children: [4, 9] },
      { adults: 1, children: [] },
    ]
    const encoded = encodeRooms(rooms)
    expect(encoded).toBe('2:4.9|1')
    expect(decodeRooms(encoded)).toEqual(rooms)
  })

  it('clamps invalid URL values and handles null fallback', () => {
    expect(decodeRooms(null)).toEqual([{ adults: 2, children: [] }])
    expect(decodeRooms('99:25')).toEqual([{ adults: 12, children: [17] }])
    expect(decodeRooms('1|2|3|4|5|6')).toHaveLength(5)
  })

  it('formats guest summary labels correctly', () => {
    expect(guestsLabel([{ adults: 1, children: [] }])).toBe('1 adult · 1 room')
    expect(
      guestsLabel([
        { adults: 2, children: [6] },
        { adults: 1, children: [3, 8] },
      ]),
    ).toBe('3 adults · 3 children · 2 rooms')
  })

  it('persists destination, dates, and rooms to sessionStorage', () => {
    const store = useTripStore.getState()
    store.setDestination({ label: 'Jaipur', lat: 26.9124, lng: 75.7873 })
    store.setDates('2026-12-20', '2026-12-23')
    store.setRooms([{ adults: 3, children: [7] }])

    const saved = JSON.parse(sessionStorage.getItem('hms-trip') || '{}') as {
      destination: { label: string }
      checkIn: string
      checkOut: string
      rooms: { adults: number; children: number[] }[]
    }
    expect(saved.destination.label).toBe('Jaipur')
    expect(saved.checkIn).toBe('2026-12-20')
    expect(saved.checkOut).toBe('2026-12-23')
    expect(saved.rooms).toEqual([{ adults: 3, children: [7] }])
  })
})
