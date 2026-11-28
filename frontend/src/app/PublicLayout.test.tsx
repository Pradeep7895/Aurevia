import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { PublicLayout } from '@/app/PublicLayout'
import type { Me } from '@/features/auth/types'
import { useAuthStore } from '@/stores/auth'

function makeGuest(): Me {
  return {
    id: 'g-1',
    email: 'guest@example.com',
    full_name: 'Riya Sharma',
    phone: null,
    role: 'guest',
    status: 'active',
    email_verified: true,
    avatar_url: null,
    preferences: {},
    loyalty_points: 0,
    created_at: '2026-01-01T00:00:00Z',
    hotel: null,
  }
}

function renderLayout(initialPath = '/') {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[initialPath]}>
        <Routes>
          <Route element={<PublicLayout />}>
            <Route path="/" element={<div>Hero content</div>} />
            <Route path="/search" element={<div>Search content</div>} />
          </Route>
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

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
    vi.fn().mockResolvedValue(new Response(JSON.stringify({ items: [], unread: 0 }), { status: 200 })),
  )
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  Object.defineProperty(window, 'scrollY', { value: 0, writable: true, configurable: true })
  useAuthStore.setState({ status: 'anonymous', user: null, accessToken: null })
})

describe('PublicLayout floating capsule navbar', () => {
  it('renders rounded-full floating capsule and compacts smoothly on scroll', () => {
    useAuthStore.setState({ status: 'authenticated', user: makeGuest() })
    const { container } = renderLayout('/')

    const header = container.querySelector('header')
    const capsule = header?.firstElementChild as HTMLElement
    const main = container.querySelector('main')
    expect(header).toHaveClass('fixed', 'top-0', 'left-0', 'w-full', 'z-40')
    expect(capsule).toHaveClass('rounded-full', 'border', 'h-12')
    expect(main).not.toHaveClass('pt-16')

    expect(screen.getByRole('link', { name: 'Explore' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'My bookings' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Assistant' })).toBeInTheDocument()

    act(() => {
      Object.defineProperty(window, 'scrollY', { value: 120, writable: true, configurable: true })
      fireEvent.scroll(window)
    })

    expect(capsule).toHaveClass('h-11')

    act(() => {
      Object.defineProperty(window, 'scrollY', { value: 0, writable: true, configurable: true })
      fireEvent.scroll(window)
    })

    expect(capsule).toHaveClass('h-12')
  })

  it('adds top clearance to main on inner pages so floating navbar does not overlap content', () => {
    const { container } = renderLayout('/search')
    const main = container.querySelector('main')
    expect(main).toHaveClass('pt-16')
  })

  it('cleans up scroll listener on unmount', () => {
    const removeSpy = vi.spyOn(window, 'removeEventListener')
    const { unmount } = renderLayout()
    unmount()
    expect(removeSpy).toHaveBeenCalledWith('scroll', expect.any(Function))
    removeSpy.mockRestore()
  })
})
