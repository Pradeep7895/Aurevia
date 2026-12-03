import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { LayoutDashboard } from 'lucide-react'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { DashboardLayout } from '@/app/DashboardLayout'
import type { Me } from '@/features/auth/types'
import { useAuthStore } from '@/stores/auth'

function makeManager(): Me {
  return {
    id: 'm-1',
    email: 'owner1@example.com',
    full_name: 'The Imperial Court Manager',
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
      slug: 'the-imperial-court',
      status: 'approved',
      rejection_reason: null,
    },
  }
}

function renderDashboard() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={['/hotel']}>
        <Routes>
          <Route
            path="/hotel"
            element={
              <DashboardLayout
                title="Aurevia Partner"
                items={[{ to: '/hotel', label: 'Today', icon: LayoutDashboard, end: true }]}
              />
            }
          >
            <Route index element={<div>Partner dashboard</div>} />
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
    vi
      .fn()
      .mockResolvedValue(new Response(JSON.stringify({ items: [], unread: 0 }), { status: 200 })),
  )
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  Object.defineProperty(window, 'scrollY', { value: 0, writable: true, configurable: true })
  useAuthStore.setState({ status: 'anonymous', user: null, accessToken: null })
})

describe('DashboardLayout floating capsule navbar', () => {
  it('renders rounded-full floating capsule, reserves top clearance, and compacts on scroll', () => {
    useAuthStore.setState({ status: 'authenticated', user: makeManager() })
    const { container } = renderDashboard()

    const header = container.querySelector('header')
    const capsule = header?.firstElementChild as HTMLElement
    const contentColumn = header?.parentElement
    expect(header).toHaveClass('fixed', 'top-0', 'right-0', 'left-0', 'z-40')
    expect(capsule).toHaveClass('rounded-full', 'border', 'h-12')
    expect(contentColumn).toHaveClass('pt-16')

    expect(screen.getByRole('link', { name: 'Today' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Account menu' })).toBeInTheDocument()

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
})
