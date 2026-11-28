import { describe, expect, it } from 'vitest'

import { formatINR } from './utils'

describe('formatINR', () => {
  it('formats paise as rupees with Indian grouping', () => {
    expect(formatINR(1_25_000_00)).toBe('₹1,25,000')
  })
})
