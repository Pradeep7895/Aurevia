import { AlertTriangle, Clock, Rocket } from 'lucide-react'
import { Link } from 'react-router'

import { Button } from '@/components/ui/button'
import { useAuthStore } from '@/stores/auth'

/** Onboarding / approval state shown above every hotel dashboard page until the listing is live. */
export function StatusBanner() {
  const hotel = useAuthStore((s) => s.user?.hotel)
  if (!hotel || hotel.status === 'approved') return null
  const config = {
    draft: {
      icon: Rocket,
      text: 'Finish setting up your property and submit it for approval to go live.',
      cta: 'Continue setup',
    },
    pending: {
      icon: Clock,
      text: 'Your listing is being reviewed. We usually respond within 48 hours.',
      cta: 'View listing',
    },
    rejected: {
      icon: AlertTriangle,
      text: `Changes needed: ${hotel.rejection_reason ?? 'see details'}`,
      cta: 'Fix and resubmit',
    },
    suspended: {
      icon: AlertTriangle,
      text: `Your listing is suspended: ${hotel.rejection_reason ?? 'contact support'}`,
      cta: 'View listing',
    },
  }[hotel.status]
  const Icon = config.icon
  return (
    <div
      className="border-warning/40 bg-warning/10 flex flex-wrap items-center justify-between gap-3 border-b px-4 py-3 sm:px-6"
      role="status"
    >
      <span className="flex items-center gap-2 text-sm font-medium">
        <Icon className="size-4 shrink-0" /> {config.text}
      </span>
      <Button size="sm" variant="outline" asChild>
        <Link to="/hotel/property">{config.cta}</Link>
      </Button>
    </div>
  )
}
