import { CircleAlert, type LucideIcon } from 'lucide-react'
import type { ReactNode } from 'react'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { errorMessage } from '@/lib/api'
import { STATUS_LABEL } from '@/lib/format'

export function EmptyState({
  icon: Icon,
  title,
  description,
  action,
}: {
  icon: LucideIcon
  title: string
  description?: string
  action?: ReactNode
}) {
  return (
    <div className="flex flex-col items-center rounded-xl border border-dashed px-6 py-14 text-center">
      <div className="bg-primary/10 text-primary rounded-full p-3">
        <Icon className="size-6" />
      </div>
      <h3 className="mt-4 font-semibold">{title}</h3>
      {description ? (
        <p className="text-muted-foreground mt-1 max-w-sm text-sm">{description}</p>
      ) : null}
      {action ? <div className="mt-5">{action}</div> : null}
    </div>
  )
}

export function ErrorState({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  return (
    <div
      role="alert"
      className="border-destructive/30 bg-destructive/5 flex flex-col items-center rounded-xl border px-6 py-10 text-center"
    >
      <CircleAlert className="text-destructive size-6" />
      <p className="mt-3 text-sm font-medium">{errorMessage(error)}</p>
      {onRetry ? (
        <Button variant="outline" size="sm" className="mt-4" onClick={onRetry}>
          Try again
        </Button>
      ) : null}
    </div>
  )
}

const STATUS_VARIANT: Record<string, 'success' | 'warning' | 'destructive' | 'info' | 'outline'> = {
  confirmed: 'success',
  checked_in: 'info',
  checked_out: 'outline',
  completed: 'outline',
  pending_payment: 'warning',
  cancelled_by_guest: 'destructive',
  cancelled_by_hotel: 'destructive',
  no_show: 'destructive',
  expired: 'outline',
  failed: 'destructive',
  approved: 'success',
  pending: 'warning',
  draft: 'outline',
  rejected: 'destructive',
  suspended: 'destructive',
  captured: 'success',
  created: 'warning',
  processed: 'success',
  active: 'success',
}

export function StatusBadge({ status }: { status: string }) {
  return (
    <Badge variant={STATUS_VARIANT[status] ?? 'outline'}>
      {STATUS_LABEL[status] ?? status.replace(/_/g, ' ').replace(/^\w/, (c) => c.toUpperCase())}
    </Badge>
  )
}
