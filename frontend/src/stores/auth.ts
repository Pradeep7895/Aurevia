import { create } from 'zustand'

import type { AuthResponse, Me, Role } from '@/features/auth/types'
import { apiFetch, setAccessTokenProvider, setRefreshHandler } from '@/lib/api'

type Status = 'loading' | 'authenticated' | 'anonymous'

interface AuthState {
  status: Status
  user: Me | null
  accessToken: string | null
  bootstrap: () => Promise<void>
  login: (email: string, password: string) => Promise<Me>
  completeSession: (res: AuthResponse) => Me
  logout: () => Promise<void>
  refresh: () => Promise<boolean>
  setUser: (user: Me) => void
}

// Only one refresh request at a time (StrictMode double effects, parallel 401s, ...).
let refreshPromise: Promise<boolean> | null = null

export const useAuthStore = create<AuthState>((set, get) => ({
  status: 'loading',
  user: null,
  accessToken: null,

  // Restore the session on page load using the httpOnly refresh cookie.
  bootstrap: async () => {
    const ok = await get().refresh()
    if (!ok) set({ status: 'anonymous', user: null, accessToken: null })
  },

  refresh: () => {
    refreshPromise ??= apiFetch<AuthResponse>('/api/v1/auth/refresh', {
      method: 'POST',
      skipRefresh: true,
    })
      .then((res) => {
        set({ status: 'authenticated', user: res.user, accessToken: res.access_token })
        return true
      })
      .catch(() => {
        set({ status: 'anonymous', user: null, accessToken: null })
        return false
      })
      .finally(() => {
        refreshPromise = null
      })
    return refreshPromise
  },

  login: async (email, password) => {
    const res = await apiFetch<AuthResponse>('/api/v1/auth/login', {
      method: 'POST',
      body: { email, password },
      skipRefresh: true,
    })
    set({ status: 'authenticated', user: res.user, accessToken: res.access_token })
    return res.user
  },

  completeSession: (res) => {
    set({ status: 'authenticated', user: res.user, accessToken: res.access_token })
    return res.user
  },

  logout: async () => {
    try {
      await apiFetch('/api/v1/auth/logout', { method: 'POST', skipRefresh: true })
    } finally {
      set({ status: 'anonymous', user: null, accessToken: null })
    }
  },

  setUser: (user) => set({ user }),
}))

setAccessTokenProvider(() => useAuthStore.getState().accessToken)
setRefreshHandler(() => useAuthStore.getState().refresh())

export function homePathFor(role: Role | undefined): string {
  if (role === 'hotel') return '/hotel'
  if (role === 'admin') return '/admin'
  return '/'
}
