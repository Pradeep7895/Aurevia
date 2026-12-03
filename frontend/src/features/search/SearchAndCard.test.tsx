import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router'
import { toast } from 'sonner'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { SignInPage } from '@/features/auth/pages/SignInPage'
import type { SearchItem } from '@/features/hotels/types'
import { GuestSelector } from '@/features/search/GuestSelector'
import { HotelCard } from '@/features/search/HotelCard'
import { SearchBar } from '@/features/search/SearchBar'
import { useAuthStore } from '@/stores/auth'
import { useTripStore } from '@/stores/trip'

vi.mock('sonner', () => ({
  toast: {
    info: vi.fn(),
    success: vi.fn(),
    error: vi.fn(),
    dismiss: vi.fn(),
  },
}))

function LocationProbe() {
  const loc = useLocation()
  return <div data-testid="loc">{loc.pathname + loc.search}</div>
}

function makeSearchItem(overrides: Partial<SearchItem> = {}): SearchItem {
  return {
    id: 'h-1',
    slug: 'imperial-court',
    name: 'The Imperial Court',
    city: 'New Delhi',
    address: 'Janpath',
    star_category: 5,
    property_type: 'heritage_hotel',
    rating_avg: 4.7,
    rating_count: 14,
    bayesian_score: 4.5,
    distance_km: 1.8,
    distance_from_user_km: null,
    couple_friendly: true,
    pay_at_hotel: true,
    featured: true,
    amenities: ['wifi', 'pool'],
    photos: ['/photo1.jpg', '/photo2.jpg'],
    popularity: 90,
    available: true,
    from_price: 550000,
    total_price: 550000,
    room_type: 'Heritage Suite',
    meal_plans: ['EP', 'CP'],
    free_cancellation: true,
    rooms_left: null,
    breakfast_available: true,
    lat: 28.625,
    lng: 77.218,
    ...overrides,
  }
}

describe('SearchBar, GuestSelector, HotelCard, and SignInPage', () => {
  beforeEach(() => {
    vi.stubGlobal(
      'matchMedia',
      vi.fn().mockReturnValue({
        matches: true,
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
      }),
    )
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(new Response(JSON.stringify([]), { status: 200 })),
    )
    useTripStore.setState({
      destination: null,
      checkIn: '2026-12-10',
      checkOut: '2026-12-12',
      rooms: [{ adults: 2, children: [] }],
    })
  })

  afterEach(() => {
    cleanup()
    vi.restoreAllMocks()
    vi.unstubAllGlobals()
    useAuthStore.setState({ status: 'anonymous', user: null, accessToken: null })
    sessionStorage.clear()
  })

  it('SearchBar shows toast when submitted without destination and navigates once set', () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter initialEntries={['/']}>
          <Routes>
            <Route path="/" element={<SearchBar />} />
            <Route path="/search" element={<LocationProbe />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    )

    fireEvent.click(screen.getByRole('button', { name: /Search/i }))
    expect(toast.info).toHaveBeenCalledTimes(1)

    act(() => {
      useTripStore.getState().setDestination({ label: 'Jaipur', lat: 26.9124, lng: 75.7873 })
    })
    fireEvent.click(screen.getByRole('button', { name: /Search/i }))
    expect(screen.getByTestId('loc').textContent).toContain('/search?place=Jaipur')
  })

  it('GuestSelector opens popover, switches presets, and increments adults', () => {
    const onChange = vi.fn()
    render(<GuestSelector rooms={[{ adults: 2, children: [] }]} onChange={onChange} />)

    fireEvent.click(screen.getByRole('button', { name: /Choose guests and rooms/i }))
    fireEvent.click(screen.getByRole('button', { name: 'Family' }))
    expect(onChange).toHaveBeenCalledWith([{ adults: 2, children: [5, 9] }])

    fireEvent.click(screen.getByRole('button', { name: 'More adults' }))
    expect(onChange).toHaveBeenCalledWith([{ adults: 3, children: [] }])
  })

  it('HotelCard displays pricing, sold out state, and wishlist toggle', () => {
    const toggle = vi.fn()
    render(
      <MemoryRouter>
        <HotelCard
          hotel={makeSearchItem({ available: false, rooms_left: null })}
          href="/hotels/imperial-court"
          wishlisted={false}
          onToggleWishlist={toggle}
        />
      </MemoryRouter>,
    )
    expect(screen.getByText('The Imperial Court')).toBeInTheDocument()
    expect(screen.getByText('Sold out for your dates')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Save to wishlist' }))
    expect(toggle).toHaveBeenCalledTimes(1)
  })

  it('SignInPage validates empty fields and redirects role home after login', async () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            access_token: 'tok-123',
            user: {
              id: 'm-1',
              email: 'owner@example.com',
              full_name: 'Hotel Owner',
              phone: null,
              role: 'hotel',
              status: 'active',
              email_verified: true,
              avatar_url: null,
              preferences: {},
              loyalty_points: 0,
              created_at: '2026-01-01T00:00:00Z',
              hotel: {
                id: 'h-1',
                name: 'The Imperial Court',
                slug: 'imperial-court',
                status: 'approved',
              },
            },
          }),
          { status: 200 },
        ),
      ),
    )

    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter initialEntries={['/signin']}>
          <Routes>
            <Route path="/signin" element={<SignInPage />} />
            <Route path="/hotel" element={<div>Hotel Manager Portal</div>} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    )

    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByText('Enter your email')).toBeInTheDocument()
    expect(screen.getByText('Enter your password')).toBeInTheDocument()

    fireEvent.change(screen.getByLabelText('Email'), { target: { value: 'owner@example.com' } })
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'SecretPass1!' } })
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))

    await waitFor(() => {
      expect(screen.getByText('Hotel Manager Portal')).toBeInTheDocument()
    })
  })

  it('SignInPage offers verification resend when EMAIL_NOT_VERIFIED occurs', async () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({ error: { code: 'EMAIL_NOT_VERIFIED', message: 'Verify your email' } }),
          { status: 403 },
        ),
      )
      .mockResolvedValueOnce(new Response(JSON.stringify({ ok: true }), { status: 200 }))
    vi.stubGlobal('fetch', fetchMock)

    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter initialEntries={['/signin']}>
          <Routes>
            <Route path="/signin" element={<SignInPage />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    )

    fireEvent.change(screen.getByLabelText('Email'), {
      target: { value: 'unverified@example.com' },
    })
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'SecretPass1!' } })
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))

    const resendBtn = await screen.findByRole('button', { name: 'Resend verification email' })
    fireEvent.click(resendBtn)

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledTimes(2)
      expect(toast.success).toHaveBeenCalledWith('Verification link sent. Check your inbox.')
    })
  })
})
