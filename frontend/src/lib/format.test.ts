import { afterEach, describe, expect, it } from 'vitest'

import {
  dateTime,
  longDate,
  nightsBetween,
  plural,
  shortDate,
  STATUS_LABEL,
  titleCase,
  toISODate,
} from '@/lib/format'

describe('format utilities', () => {
  afterEach(() => {
    sessionStorage.clear()
  })

  it('formats dates and night counts accurately', () => {
    expect(toISODate(new Date(2026, 11, 5))).toBe('2026-12-05')
    expect(shortDate('2026-12-05')).toContain('5 Dec')
    expect(longDate('2026-12-05')).toContain('2026')
    expect(dateTime('2026-12-05T14:30:00')).toContain('2:30 PM')
    expect(nightsBetween('2026-12-05', '2026-12-08')).toBe(3)
    expect(nightsBetween('2026-12-05', '2026-12-05')).toBe(0)
  })

  it('pluralizes and title-cases status strings', () => {
    expect(plural(1, 'night')).toBe('1 night')
    expect(plural(3, 'night')).toBe('3 nights')
    expect(plural(2, 'child', 'children')).toBe('2 children')
    expect(titleCase('cancelled_by_guest')).toBe('Cancelled By Guest')
    expect(STATUS_LABEL.pending_payment).toBe('Awaiting payment')
  })
})
