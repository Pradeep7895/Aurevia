import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { LayoutDashboard } from 'lucide-react'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { DashboardLayout } from '@/app/DashboardLayout'
import type { Me } from '@/features/auth/types'
import { ChatCard } from '@/features/chat/ChatCards'
import { ChatView } from '@/features/chat/ChatView'
import { ChatWidget } from '@/features/chat/ChatWidget'
import type { useChat } from '@/features/chat/useChat'
import { useAuthStore } from '@/stores/auth'

function makeUser(overrides: Partial<Me>): Me {
  return {
    id: 'u-1',
    email: 'user@example.com',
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
    ...overrides,
  }
}

function fakeChat(): ReturnType<typeof useChat> {
  return {
    threadId: null,
    items: [],
    status: null,
    streaming: false,
    interrupt: null,
    error: null,
    available: true,
    send: vi.fn().mockResolvedValue(undefined),
    resume: vi.fn().mockResolvedValue(undefined),
    reset: vi.fn(),
    open: vi.fn(),
  }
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
    vi.fn().mockResolvedValue(new Response(JSON.stringify({ available: true }), { status: 200 })),
  )
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  useAuthStore.setState({ status: 'anonymous', user: null, accessToken: null })
})

describe('Role-based ChatView & ChatWidget', () => {
  it('shows guest discovery suggestions and location prompt for guests', () => {
    useAuthStore.setState({ status: 'authenticated', user: makeUser({ role: 'guest' }) })
    render(
      <MemoryRouter>
        <ChatView chat={fakeChat()} />
      </MemoryRouter>,
    )

    expect(screen.getByText(/where are you headed\?/i)).toBeInTheDocument()
    expect(screen.getByText('Hotels near me for tonight')).toBeInTheDocument()
    expect(screen.getByText(/Share location for/i)).toBeInTheDocument()
  })

  it('shows hotel manager operational suggestions and hides location prompt for hotel managers', () => {
    useAuthStore.setState({
      status: 'authenticated',
      user: makeUser({
        id: 'mgr-1',
        role: 'hotel',
        full_name: 'Vikram Oberoi',
        hotel: {
          id: 'h-1',
          name: 'The Imperial Court',
          slug: 'the-imperial-court',
          status: 'approved',
          rejection_reason: null,
        },
      }),
    })

    const chat = fakeChat()
    render(
      <MemoryRouter>
        <ChatView chat={chat} />
      </MemoryRouter>,
    )

    expect(screen.getByText(/how's the front desk today\?/i)).toBeInTheDocument()
    const chip = screen.getByRole('button', {
      name: /Which rooms are dirty or under maintenance\?/i,
    })
    expect(chip).toBeInTheDocument()
    expect(screen.getByText(/Show recent bookings and guest details/i)).toBeInTheDocument()
    expect(screen.getByText(/Who is currently checked in\?/i)).toBeInTheDocument()
    expect(screen.queryByText(/Hotels near me for tonight/i)).not.toBeInTheDocument()
    expect(screen.queryByText(/Share location for/i)).not.toBeInTheDocument()
    expect(
      screen.getByPlaceholderText(/Ask about today's bookings, guests, rooms or housekeeping/i),
    ).toBeInTheDocument()

    fireEvent.click(chip)
    expect(chat.send).toHaveBeenCalledWith('Which rooms are dirty or under maintenance?')
  })

  it('ChatWidget routes full-screen button to /hotel/assistant for managers', () => {
    useAuthStore.setState({
      status: 'authenticated',
      user: makeUser({ id: 'mgr-2', role: 'hotel', full_name: 'Hotel Manager' }),
    })

    render(
      <MemoryRouter initialEntries={['/hotel']}>
        <ChatWidget />
      </MemoryRouter>,
    )

    fireEvent.click(screen.getByRole('button', { name: /Open Aurevia Intelligence/i }))
    expect(screen.getByRole('region', { name: 'Hotel operations assistant' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Open full screen' })).toHaveAttribute(
      'href',
      '/hotel/assistant',
    )
  })

  it('DashboardLayout mounts assistant launcher for both admin and hotel roles', () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    useAuthStore.setState({
      status: 'authenticated',
      user: makeUser({ id: 'adm-1', role: 'admin', full_name: 'Pradeep' }),
    })
    const { unmount } = render(
      <QueryClientProvider client={qc}>
        <MemoryRouter initialEntries={['/admin']}>
          <Routes>
            <Route
              path="/admin"
              element={
                <DashboardLayout
                  title="Control"
                  items={[{ to: '/admin', label: 'Overview', icon: LayoutDashboard, end: true }]}
                />
              }
            >
              <Route index element={<div>Admin</div>} />
            </Route>
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    )
    const adminLauncher = screen.getByRole('button', { name: /Open Aurevia Intelligence/i })
    expect(adminLauncher).toBeInTheDocument()
    fireEvent.click(adminLauncher)
    expect(
      screen.getByRole('region', { name: 'Super Admin platform assistant' }),
    ).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Open full screen' })).toHaveAttribute(
      'href',
      '/admin/assistant',
    )
    unmount()

    useAuthStore.setState({
      status: 'authenticated',
      user: makeUser({ id: 'mgr-3', role: 'hotel', full_name: 'Partner' }),
    })
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter initialEntries={['/hotel']}>
          <Routes>
            <Route
              path="/hotel"
              element={
                <DashboardLayout
                  title="Partner"
                  items={[{ to: '/hotel', label: 'Today', icon: LayoutDashboard, end: true }]}
                />
              }
            >
              <Route index element={<div>Partner</div>} />
            </Route>
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    )
    expect(screen.getByRole('button', { name: /Open Aurevia Intelligence/i })).toBeInTheDocument()
  })

  it('renders Super Admin role prompt, suggestions, placeholder, and hides location sharing', () => {
    useAuthStore.setState({
      status: 'authenticated',
      user: makeUser({ id: 'adm-2', role: 'admin', full_name: 'Pradeep Chaudhary' }),
    })
    const chat = fakeChat()
    render(
      <MemoryRouter initialEntries={['/admin/assistant']}>
        <ChatView chat={chat} />
      </MemoryRouter>,
    )

    expect(screen.getByText(/Hi Pradeep, here's the platform pulse\./i)).toBeInTheDocument()
    const chip = screen.getByRole('button', {
      name: /Platform overview & GMV for the last 30 days/i,
    })
    expect(chip).toBeInTheDocument()
    expect(
      screen.getByText('Show pending hotels, cancel requests & reported reviews'),
    ).toBeInTheDocument()
    expect(screen.getByText('Check recent security & Super Admin audit logs')).toBeInTheDocument()
    expect(screen.getByText('Show failed payments and recent refunds')).toBeInTheDocument()
    expect(
      screen.getByPlaceholderText('Ask about GMV, pending hotels, payments, users or audit logs…'),
    ).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Share location/i })).not.toBeInTheDocument()
    expect(screen.getByText('Platform Control')).toBeInTheDocument()

    fireEvent.click(chip)
    expect(chat.send).toHaveBeenCalledWith('Platform overview & GMV for the last 30 days')
  })

  it('renders Super Admin ChatCards with deep links to /admin portals', () => {
    render(
      <MemoryRouter>
        <ChatCard
          interrupt={null}
          onResume={vi.fn()}
          card={{
            card: 'admin_overview',
            data: {
              start: '2026-11-04',
              end: '2026-12-03',
              totals: {
                gmv: 2500000,
                commission: 300000,
                bookings: 18,
                chatbot_bookings: 6,
                cancellation_rate: 5.5,
                active_hotels: 12,
                pending_hotels: 2,
                new_users: 44,
                pending_cancel_requests: 1,
                reported_reviews: 2,
              },
              top_hotels: [
                { hotel_id: 'h-1', name: 'Aurevia Grand', city: 'Udaipur', gmv: 900000 },
              ],
              top_cities: [{ city: 'Udaipur', gmv: 900000 }],
            },
          }}
        />
        <ChatCard
          interrupt={null}
          onResume={vi.fn()}
          card={{
            card: 'admin_queues',
            data: {
              pending_hotels: [
                {
                  id: 'h-pend-1',
                  name: 'Aurevia Hills Shimla',
                  city: 'Shimla',
                  star_category: 5,
                  owner_email: 'owner@shimla.example',
                },
              ],
              cancel_requests: [
                {
                  id: 'cr-1',
                  booking_code: 'HMS-ADM-001',
                  hotel: 'Aurevia Grand',
                  reason: 'Maintenance repair',
                },
              ],
              reported_reviews: [],
            },
          }}
        />
        <ChatCard
          interrupt={null}
          onResume={vi.fn()}
          card={{
            card: 'admin_audit_logs',
            data: {
              items: [
                {
                  id: 'aud-1',
                  actor: 'rogue@test.example',
                  action: 'auth.super_admin_denied',
                  entity: 'user',
                  entity_id: 'u-1',
                  outcome: 'denied',
                  request_id: 'req-1',
                  ip: '203.0.113.10',
                  at: '2026-12-03T10:00:00Z',
                },
              ],
            },
          }}
        />
      </MemoryRouter>,
    )

    expect(screen.getByText('Platform overview')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Open Overview/i })).toHaveAttribute('href', '/admin')
    expect(screen.getByText(/Aurevia Hills Shimla/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Hotels queue/i })).toHaveAttribute(
      'href',
      '/admin/hotels',
    )
    expect(screen.getByText('auth.super_admin_denied')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Full audit log/i })).toHaveAttribute(
      'href',
      '/admin/audit',
    )
  })

  it('renders manager operational ChatCards with deep links', () => {
    render(
      <MemoryRouter>
        <ChatCard
          interrupt={null}
          onResume={vi.fn()}
          card={{
            card: 'manager_rooms',
            data: {
              counts: {
                total: 10,
                active: 9,
                maintenance: 1,
                blocked: 0,
                dirty: 2,
                clean: 7,
                inspected: 0,
                out_of_order: 1,
              },
              rooms: [
                {
                  id: 'r-1',
                  room_number: '102',
                  floor: 1,
                  room_type: 'Deluxe Room',
                  status: 'maintenance',
                  housekeeping_status: 'dirty',
                  occupied_by: null,
                  booking_code: null,
                },
              ],
              total_matching: 1,
            },
          }}
        />
        <ChatCard
          interrupt={null}
          onResume={vi.fn()}
          card={{
            card: 'manager_booking_detail',
            data: {
              code: 'HMS-778899',
              status: 'checked_in',
              check_in: '2026-12-02',
              check_out: '2026-12-04',
              nights: 2,
              guest_name: 'Ananya Rao',
              guest_email: 'ananya@example.com',
              guest_phone: '9876543210',
              total: 500000,
              amount_paid: 500000,
              extra_charges: 0,
              balance_due: 0,
              rooms: [
                {
                  id: 'br-1',
                  room_type_name: 'Deluxe Room',
                  meal_plan: 'CP',
                  room_number: '201',
                  adults: 2,
                },
              ],
            },
          }}
        />
      </MemoryRouter>,
    )

    expect(screen.getByText('Room 102')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Open Room grid/i })).toHaveAttribute(
      'href',
      '/hotel/grid',
    )
    expect(screen.getByText('Ananya Rao')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Open desk/i })).toHaveAttribute(
      'href',
      '/hotel/bookings/HMS-778899',
    )
  })
})
