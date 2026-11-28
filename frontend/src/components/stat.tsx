import type { LucideIcon } from 'lucide-react'

import { Card, CardContent } from '@/components/ui/card'

export function Stat({
  label,
  value,
  hint,
  icon: Icon,
}: {
  label: string
  value: string | number
  hint?: string
  icon?: LucideIcon
}) {
  return (
    <Card>
      <CardContent className="flex items-start justify-between gap-3 p-5">
        <div className="min-w-0">
          <p className="text-muted-foreground text-xs font-semibold tracking-wide uppercase">
            {label}
          </p>
          <p className="mt-1 truncate text-2xl font-extrabold tracking-tight tabular-nums">
            {value}
          </p>
          {hint ? <p className="text-muted-foreground mt-0.5 text-xs">{hint}</p> : null}
        </div>
        {Icon ? (
          <div className="bg-primary/10 text-primary rounded-lg p-2">
            <Icon className="size-4" />
          </div>
        ) : null}
      </CardContent>
    </Card>
  )
}
