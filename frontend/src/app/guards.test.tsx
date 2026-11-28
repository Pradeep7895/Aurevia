import { cleanup, render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, describe, expect, it } from 'vitest'

import { RedirectIfAuthed, RequireRole } from '@/app/guards'
import { safeNextRedirect } from '@/features/auth/pages/SignInPage'
import type { Me } from '@/features/auth/types'
import { useAuthStore } from '@/stores/auth'

function makeUser(role: Me['role']): Me {
  return {
    id: `u-${role}`,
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

describe('route auth guards', () => {
  afterEach(() => {
    cleanup()
    useAuthStore.setState({ status: 'anonymous', user: null, accessToken: null })
  })

  it('shows spinner while auth status is loading', () => {
    useAuthStore.setState({ status: 'loading', user: null, accessToken: null })
    render(
      <MemoryRouter>
        <RequireRole roles={['guest']}>
          <div>Protected</div>
        </RequireRole>
      </MemoryRouter>,
    )
    expect(screen.getByLabelText('Loading')).toBeInTheDocument()
    expect(screen.queryByText('Protected')).not.toBeInTheDocument()
  })

  it('redirects anonymous users to signin with encoded next param', () => {
    useAuthStore.setState({ status: 'anonymous', user: null, accessToken: null })
    render(
      <MemoryRouter initialEntries={['/bookings?tab=upcoming']}>
        <Routes>
          <Route
            path="/bookings"
            element={
              <RequireRole roles={['guest']}>
                <div>My bookings</div>
              </RequireRole>
            }
          />
          <Route path="/signin" element={<div>Sign in screen</div>} />
        </Routes>
      </MemoryRouter>,
    )
    expect(screen.getByText('Sign in screen')).toBeInTheDocument()
  })

  it('redirects authenticated users with wrong role to their portal home', () => {
    useAuthStore.setState({ status: 'authenticated', user: makeUser('hotel'), accessToken: 'tok' })
    render(
      <MemoryRouter initialEntries={['/admin']}>
        <Routes>
          <Route
            path="/admin"
            element={
              <RequireRole roles={['admin']}>
                <div>Admin only</div>
              </RequireRole>
            }
          />
          <Route path="/hotel" element={<div>Hotel dashboard</div>} />
        </Routes>
      </MemoryRouter>,
    )
    expect(screen.getByText('Hotel dashboard')).toBeInTheDocument()
  })

  it('renders protected children for authorized roles and redirects away from public auth pages', () => {
    useAuthStore.setState({ status: 'authenticated', user: makeUser('admin'), accessToken: 'tok' })
    render(
      <MemoryRouter initialEntries={['/signin']}>
        <Routes>
          <Route
            path="/signin"
            element={
              <RedirectIfAuthed>
                <div>Sign in form</div>
              </RedirectIfAuthed>
            }
          />
          <Route
            path="/admin"
            element={
              <RequireRole roles={['admin']}>
                <div>Admin console</div>
              </RequireRole>
            }
          />
        </Routes>
      </MemoryRouter>,
    )
    expect(screen.getByText('Admin console')).toBeInTheDocument()
  })

  it('rejects protocol-relative and backslash next redirects (AUR-014)', () => {
    expect(safeNextRedirect('/bookings?tab=upcoming')).toBe('/bookings?tab=upcoming')
    expect(safeNextRedirect('//evil.example')).toBeNull()
    expect(safeNextRedirect('/\\evil.example')).toBeNull()
    expect(safeNextRedirect('https://evil.example')).toBeNull()
    expect(safeNextRedirect(null)).toBeNull()
  })
})
