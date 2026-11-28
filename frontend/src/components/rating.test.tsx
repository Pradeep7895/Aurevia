import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'

import { RatingPill, ratingWord, Stars } from '@/components/rating'

describe('rating components', () => {
  afterEach(() => {
    cleanup()
  })

  it('maps numeric ratings to descriptive labels', () => {
    expect(ratingWord(4.8)).toBe('Exceptional')
    expect(ratingWord(4.3)).toBe('Excellent')
    expect(ratingWord(3.9)).toBe('Very good')
    expect(ratingWord(3.4)).toBe('Good')
    expect(ratingWord(2.5)).toBe('Fair')
    expect(ratingWord(0)).toBe('New')
  })

  it('renders New listing when rating count is zero', () => {
    render(<RatingPill rating={0} count={0} />)
    expect(screen.getByText('New listing')).toBeInTheDocument()
  })

  it('renders stacked and inline rating pills and stars', () => {
    render(
      <div>
        <Stars count={5} />
        <RatingPill rating={4.6} count={1} stacked />
        <RatingPill rating={4.3} count={8} />
      </div>,
    )
    expect(screen.getByLabelText('5 star')).toBeInTheDocument()
    expect(screen.getByText('4.6')).toBeInTheDocument()
    expect(screen.getByText('1 review')).toBeInTheDocument()
    expect(screen.getByText('4.3')).toBeInTheDocument()
    expect(screen.getByText(/8 reviews/)).toBeInTheDocument()
  })
})
