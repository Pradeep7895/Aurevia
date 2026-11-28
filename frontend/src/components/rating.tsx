import { Star } from 'lucide-react'

import { cn } from '@/lib/utils'

export function Stars({ count, className }: { count: number; className?: string }) {
  return (
    <span
      className={cn('inline-flex items-center gap-0.5', className)}
      aria-label={`${count} star`}
    >
      {Array.from({ length: count }).map((_, i) => (
        <Star key={i} className="fill-accent text-accent size-3.5" aria-hidden />
      ))}
    </span>
  )
}

export function ratingWord(r: number): string {
  if (r >= 4.6) return 'Exceptional'
  if (r >= 4.2) return 'Excellent'
  if (r >= 3.8) return 'Very good'
  if (r >= 3.3) return 'Good'
  if (r > 0) return 'Fair'
  return 'New'
}

export function RatingPill({
  rating,
  count,
  size = 'md',
  stacked = false,
}: {
  rating: number
  count: number
  size?: 'sm' | 'md'
  stacked?: boolean
}) {
  if (!count) {
    return <span className="text-muted-foreground text-xs font-medium">New listing</span>
  }
  if (stacked) {
    return (
      <div className="flex flex-col items-end text-right shrink-0">
        <div className="inline-flex items-center gap-1.5">
          <span className="font-semibold text-xs leading-none">{ratingWord(rating)}</span>
          <span
            className={cn(
              'bg-primary text-primary-foreground rounded-md font-bold tabular-nums',
              size === 'sm' ? 'px-1.5 py-0.5 text-xs' : 'px-2 py-1 text-sm',
            )}
          >
            {rating.toFixed(1)}
          </span>
        </div>
        <span className="text-muted-foreground text-[11px] mt-0.5 whitespace-nowrap">
          {count} review{count === 1 ? '' : 's'}
        </span>
      </div>
    )
  }
  return (
    <span className="inline-flex items-center gap-2 shrink-0">
      <span
        className={cn(
          'bg-primary text-primary-foreground rounded-md font-bold tabular-nums',
          size === 'sm' ? 'px-1.5 py-0.5 text-xs' : 'px-2 py-1 text-sm',
        )}
      >
        {rating.toFixed(1)}
      </span>
      <span className="text-sm">
        <span className="font-semibold">{ratingWord(rating)}</span>{' '}
        <span className="text-muted-foreground">
          · {count} review{count === 1 ? '' : 's'}
        </span>
      </span>
    </span>
  )
}

export function StarInput({
  value,
  onChange,
  label,
}: {
  value: number
  onChange: (v: number) => void
  label: string
}) {
  return (
    <div className="flex items-center justify-between gap-4">
      <span className="text-sm font-medium">{label}</span>
      <div role="radiogroup" aria-label={label} className="flex gap-1">
        {[1, 2, 3, 4, 5].map((n) => (
          <button
            key={n}
            type="button"
            role="radio"
            aria-checked={value === n}
            aria-label={`${n} star${n === 1 ? '' : 's'}`}
            onClick={() => onChange(n)}
            className="focus-visible:ring-ring/50 rounded p-0.5 outline-none focus-visible:ring-2"
          >
            <Star
              className={cn(
                'size-6 transition-colors',
                n <= value ? 'fill-accent text-accent' : 'text-muted-foreground/40',
              )}
            />
          </button>
        ))}
      </div>
    </div>
  )
}
