import { ShieldAlert } from 'lucide-react'

import { Badge } from '@/components/ui/badge'
import type { GuestRisk } from '@/features/booking/types'

/** Flags a guest with a history of no-shows or heavy cancelling (hotel and admin views). */
export function RiskBadge({ risk }: { risk?: GuestRisk }) {
  if (!risk || risk.level === 'low') return null
  return (
    <Badge
      variant={risk.level === 'high' ? 'destructive' : 'warning'}
      className="gap-1 whitespace-nowrap"
      title={`${risk.stays} stays · ${risk.no_shows} no-shows · ${risk.cancellations} cancellations`}
    >
      <ShieldAlert className="size-3" aria-hidden="true" />
      {risk.level === 'high' ? 'High risk' : 'Watch'}: {risk.reasons.join(', ')}
    </Badge>
  )
}
