import { Loader2 } from 'lucide-react'
import type { ReactNode } from 'react'
import { Navigate, useLocation } from 'react-router'

import { BrandMonogram } from '@/components/brand-logo'
import type { Role } from '@/features/auth/types'
import { homePathFor, useAuthStore } from '@/stores/auth'

export function FullPageSpinner() {
  return (
    <div className="flex min-h-[50vh] flex-col items-center justify-center gap-3" aria-busy="true">
      <BrandMonogram className="size-10" />
      <Loader2 className="text-brand-gold size-5 animate-spin" aria-label="Loading" />
    </div>
  )
}

/** Renders children only for signed-in users with one of `roles`. */
export function RequireRole({ roles, children }: { roles: Role[]; children: ReactNode }) {
  const { status, user } = useAuthStore()
  const location = useLocation()

  if (status === 'loading') return <FullPageSpinner />
  if (status === 'anonymous' || !user) {
    const next = encodeURIComponent(location.pathname + location.search)
    return <Navigate to={`/signin?next=${next}`} replace />
  }
  if (!roles.includes(user.role)) return <Navigate to={homePathFor(user.role)} replace />
  return <>{children}</>
}

/** Signed-in users visiting /signin etc. go to their home. */
export function RedirectIfAuthed({ children }: { children: ReactNode }) {
  const { status, user } = useAuthStore()
  if (status === 'loading') return <FullPageSpinner />
  if (status === 'authenticated' && user) return <Navigate to={homePathFor(user.role)} replace />
  return <>{children}</>
}
