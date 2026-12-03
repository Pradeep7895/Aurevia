import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { toast } from 'sonner'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { NotificationBell } from '@/components/notification-bell'
import type { Me } from '@/features/auth/types'
import { useAuthStore } from '@/stores/auth'

vi.mock('sonner', () => ({
  toast: {
    info: vi.fn(),
  },
}))

function makeUser(role: Me['role'], id = 'u-1'): Me {
  return {
    id,
    email: `${role}@example.com`,
    full_name: 'Test User',
    phone: null,
    role,
    status: 'active',
    email_verified: true,
    avatar_url: null,
    preferences: {},
    loyalty_points: 0,
    created_at: '2026-01-01T00:00:00Z',
    hotel: null,
  }
}

describe('NotificationBell role filtering and user-switch reset', () => {
  afterEach(() => {
    cleanup()
    vi.restoreAllMocks()
    vi.unstubAllGlobals()
    useAuthStore.setState({ status: 'anonymous', user: null, accessToken: null })
  })

  it('does not toast initial notifications on login, and only toasts subsequent incoming new_booking for hotel role', async () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    const initial = {
      items: [
        {
          id: 'n-1',
          type: 'new_booking',
          title: 'Old booking',
          body: 'Past stay',
          data: {},
          read_at: null,
          created_at: '2026-11-26T00:00:00Z',
        },
      ],
      unread: 1,
    }
    const updated = {
      items: [
        {
          id: 'n-2',
          type: 'new_booking',
          title: 'New booking',
          body: 'Room booked',
          data: {},
          read_at: null,
          created_at: '2026-11-26T01:00:00Z',
        },
        ...initial.items,
      ],
      unread: 2,
    }
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(new Response(JSON.stringify(initial), { status: 200 }))
      .mockResolvedValueOnce(new Response(JSON.stringify(updated), { status: 200 }))
    vi.stubGlobal('fetch', fetchMock)

    useAuthStore.setState({
      status: 'authenticated',
      user: makeUser('hotel', 'mgr-1'),
      accessToken: 't',
    })

    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter>
          <NotificationBell />
        </MemoryRouter>
      </QueryClientProvider>,
    )

    await screen.findByLabelText('Notifications, 1 unread')
    expect(toast.info).not.toHaveBeenCalled()

    await qc.invalidateQueries({ queryKey: ['notifications'] })

    await waitFor(() =>
      expect(toast.info).toHaveBeenCalledWith('New booking', { description: 'Room booked' }),
    )
  })
})
