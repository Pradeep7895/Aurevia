import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { GoogleCallbackPage } from '@/features/auth/pages/GoogleCallbackPage'
import { SignInPage } from '@/features/auth/pages/SignInPage'
import { SignUpPage } from '@/features/auth/pages/SignUpPage'
import { useAuthStore } from '@/stores/auth'

function jsonResponse(body: unknown, status = 200) {
  return Promise.resolve(
    new Response(JSON.stringify(body), {
      status,
      headers: { 'Content-Type': 'application/json' },
    }),
  )
}

function makeAuthPayload(role: 'guest' | 'hotel' | 'admin' = 'guest', linked = false) {
  return {
    access_token: 'jwt-access-123',
    token_type: 'bearer',
    expires_in: 900,
    next_path: null,
    linked,
    user: {
      id: `u-${role}`,
      email: `${role}@example.com`,
      full_name: 'Riya Sharma',
      phone: null,
      role,
      status: 'active',
      email_verified: true,
      auth_provider: 'google',
      has_password: false,
      google_linked: true,
      avatar_url: null,
      preferences: {},
      loyalty_points: 0,
      created_at: '2026-01-01T00:00:00Z',
      hotel:
        role === 'hotel'
          ? {
              id: 'h-1',
              name: 'Aurevia Inn',
              slug: 'aurevia-inn',
              status: 'approved',
              rejection_reason: null,
            }
          : null,
    },
  }
}

describe('Google OAuth frontend UI and callback flow', () => {
  beforeEach(() => {
    Object.defineProperty(window, 'matchMedia', {
      writable: true,
      value: vi.fn().mockImplementation((query: string) => ({
        matches: false,
        media: query,
        onchange: null,
        addListener: vi.fn(),
        removeListener: vi.fn(),
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
        dispatchEvent: vi.fn(),
      })),
    })
  })

  afterEach(() => {
    cleanup()
    vi.restoreAllMocks()
    useAuthStore.setState({ status: 'anonymous', user: null, accessToken: null })
  })

  it('renders Continue with Google on both SignInPage and SignUpPage', () => {
    render(
      <MemoryRouter>
        <SignInPage />
      </MemoryRouter>,
    )
    expect(screen.getByRole('button', { name: /Continue with Google/i })).toBeInTheDocument()
    expect(screen.getByText('OR')).toBeInTheDocument()
    expect(screen.getByLabelText('Email')).toBeInTheDocument()
    cleanup()

    render(
      <MemoryRouter>
        <SignUpPage />
      </MemoryRouter>,
    )
    expect(screen.getByRole('button', { name: /Continue with Google/i })).toBeInTheDocument()
    expect(screen.getByText('OR')).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: /Guest/i })).toBeInTheDocument()
  })

  it('handles cancelled Google auth gracefully', () => {
    render(
      <MemoryRouter initialEntries={['/auth/google/callback?error=access_denied']}>
        <Routes>
          <Route path="/auth/google/callback" element={<GoogleCallbackPage />} />
        </Routes>
      </MemoryRouter>,
    )
    expect(screen.getByText(/Google sign-in was cancelled/i)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Back to sign in/i })).toBeInTheDocument()
  })

  it('completes callback and redirects according to backend role', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(() => jsonResponse(makeAuthPayload('hotel')))

    render(
      <MemoryRouter initialEntries={['/auth/google/callback?code=c123&state=state-xyz-12345678']}>
        <Routes>
          <Route path="/auth/google/callback" element={<GoogleCallbackPage />} />
          <Route path="/hotel" element={<div>Hotel dashboard</div>} />
        </Routes>
      </MemoryRouter>,
    )

    await waitFor(() => {
      expect(screen.getByText('Hotel dashboard')).toBeInTheDocument()
    })
    expect(useAuthStore.getState().status).toBe('authenticated')
    expect(useAuthStore.getState().user?.role).toBe('hotel')
  })

  it('prompts for password when existing email/password account requires linking', async () => {
    const fetchMock = vi
      .spyOn(globalThis, 'fetch')
      .mockImplementationOnce(() =>
        jsonResponse(
          {
            error: {
              code: 'ACCOUNT_LINK_REQUIRED',
              message: 'Confirm password',
              details: {
                link_token: 'link-tok-1234567890abcdef',
                email: 'existing@example.com',
                next: '/admin',
              },
            },
          },
          409,
        ),
      )
      .mockImplementationOnce(() => jsonResponse(makeAuthPayload('admin', true)))

    render(
      <MemoryRouter initialEntries={['/auth/google/callback?code=c999&state=state-link-123456']}>
        <Routes>
          <Route path="/auth/google/callback" element={<GoogleCallbackPage />} />
          <Route path="/admin" element={<div>Admin console</div>} />
        </Routes>
      </MemoryRouter>,
    )

    await waitFor(() => {
      expect(screen.getByText(/Link your Google account/i)).toBeInTheDocument()
    })

    fireEvent.change(screen.getByLabelText(/AUREVIA password/i), {
      target: { value: 'Secret@123' },
    })
    fireEvent.click(screen.getByRole('button', { name: /Confirm & link Google/i }))

    await waitFor(() => {
      expect(screen.getByText('Admin console')).toBeInTheDocument()
    })
    expect(fetchMock).toHaveBeenCalledTimes(2)
    expect(useAuthStore.getState().user?.role).toBe('admin')
  })
})
