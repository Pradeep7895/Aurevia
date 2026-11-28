import { act, cleanup, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, describe, expect, it } from 'vitest'

import { Logo } from '@/app/PublicLayout'
import type { Me } from '@/features/auth/types'
import { NotFoundPage } from '@/pages/NotFoundPage'
import { homePathFor, useAuthStore } from '@/stores/auth'

function makeUser(overrides: Partial<Me>): Me {
  return {
    id: 'u-1',
    email: 'user@example.com',
    full_name: 'Test User',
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

afterEach(() => {
  cleanup()
  useAuthStore.setState({ status: 'anonymous', user: null, accessToken: null })
})

describe('homePathFor', () => {
  it('resolves home route by role', () => {
    expect(homePathFor(undefined)).toBe('/')
    expect(homePathFor('guest')).toBe('/')
    expect(homePathFor('hotel')).toBe('/hotel')
    expect(homePathFor('admin')).toBe('/admin')
  })
})

describe('Logo role-aware navigation', () => {
  it('links to guest landing page when anonymous or guest', () => {
    useAuthStore.setState({ status: 'anonymous', user: null })
    render(
      <MemoryRouter>
        <Logo />
      </MemoryRouter>,
    )
    expect(screen.getByRole('link', { name: /AUREVIA/i })).toHaveAttribute('href', '/')

    act(() => {
      useAuthStore.setState({ status: 'authenticated', user: makeUser({ role: 'guest' }) })
    })
    expect(screen.getByRole('link', { name: /AUREVIA/i })).toHaveAttribute('href', '/')
  })

  it('links to assigned hotel manager dashboard for hotel managers', () => {
    useAuthStore.setState({
      status: 'authenticated',
      user: makeUser({
        role: 'hotel',
        email: 'owner1@example.com',
        full_name: 'The Imperial Court Manager',
        hotel: {
          id: 'h-imperial',
          name: 'The Imperial Court',
          slug: 'the-imperial-court',
          status: 'approved',
          rejection_reason: null,
        },
      }),
    })

    render(
      <MemoryRouter initialEntries={['/hotel/property']}>
        <Logo />
      </MemoryRouter>,
    )

    expect(screen.getByRole('link', { name: /AUREVIA/i })).toHaveAttribute('href', '/hotel')
  })

  it('links to super admin dashboard for admins', () => {
    useAuthStore.setState({
      status: 'authenticated',
      user: makeUser({ role: 'admin', email: 'admin@example.com' }),
    })

    render(
      <MemoryRouter initialEntries={['/admin/users']}>
        <Logo />
      </MemoryRouter>,
    )

    expect(screen.getByRole('link', { name: /AUREVIA/i })).toHaveAttribute('href', '/admin')
  })

  it('updates destination once session refreshes after page reload', () => {
    useAuthStore.setState({ status: 'loading', user: null })
    render(
      <MemoryRouter initialEntries={['/hotel']}>
        <Logo />
      </MemoryRouter>,
    )
    expect(screen.getByRole('link', { name: /AUREVIA/i })).toHaveAttribute('href', '/')

    act(() => {
      useAuthStore.setState({
        status: 'authenticated',
        user: makeUser({
          role: 'hotel',
          hotel: {
            id: 'h-any',
            name: 'Any Assigned Hotel',
            slug: 'any-assigned-hotel',
            status: 'approved',
            rejection_reason: null,
          },
        }),
      })
    })
    expect(screen.getByRole('link', { name: /AUREVIA/i })).toHaveAttribute('href', '/hotel')
  })
})

describe('NotFoundPage role-aware back link', () => {
  it('routes back to the current role home page', () => {
    useAuthStore.setState({ status: 'authenticated', user: makeUser({ role: 'hotel' }) })
    render(
      <MemoryRouter>
        <NotFoundPage />
      </MemoryRouter>,
    )
    expect(screen.getByRole('link', { name: /Back to home/i })).toHaveAttribute('href', '/hotel')
  })
})
