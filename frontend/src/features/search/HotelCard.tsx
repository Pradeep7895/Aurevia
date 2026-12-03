import { BadgeCheck, Building2, Coffee, Heart, MapPin, Navigation } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'

import { RatingPill, Stars } from '@/components/rating'
import { Badge } from '@/components/ui/badge'
import type { SearchItem } from '@/features/hotels/types'
import { formatINR, titleCase } from '@/lib/format'
import { cn } from '@/lib/utils'

export function PhotoStrip({
  photos,
  alt,
  className,
}: {
  photos: string[]
  alt: string
  className?: string
}) {
  const [i, setI] = useState(0)
  const [error, setError] = useState(false)
  const src = photos[i] ?? photos[0]
  return (
    <div
      className={cn(
        'group bg-muted relative flex items-center justify-center overflow-hidden',
        className,
      )}
    >
      {src && !error ? (
        <img
          src={src}
          alt={alt}
          loading="lazy"
          onError={() => setError(true)}
          className="size-full object-cover transition-transform duration-500 group-hover:scale-105"
        />
      ) : (
        <Building2 className="text-muted-foreground/30 size-10" />
      )}
      {photos.length > 1 ? (
        <div className="absolute inset-x-0 bottom-2 flex justify-center gap-1">
          {photos.slice(0, 5).map((_, n) => (
            <button
              key={n}
              type="button"
              aria-label={`Photo ${n + 1}`}
              onClick={(e) => {
                e.preventDefault()
                setI(n)
              }}
              className={cn(
                'size-1.5 rounded-full bg-white/60 transition-all',
                n === i && 'w-4 bg-white',
              )}
            />
          ))}
        </div>
      ) : null}
    </div>
  )
}

export function HotelCard({
  hotel,
  href,
  highlighted,
  onHover,
  wishlisted,
  onToggleWishlist,
}: {
  hotel: SearchItem
  href: string
  highlighted?: boolean
  onHover?: (id: string | null) => void
  wishlisted?: boolean
  onToggleWishlist?: () => void
}) {
  const soldOut = !hotel.available
  return (
    <article
      onMouseEnter={() => onHover?.(hotel.id)}
      onMouseLeave={() => onHover?.(null)}
      className={cn(
        'bg-card group relative grid overflow-hidden rounded-2xl border transition-shadow sm:grid-cols-[220px_1fr] lg:grid-cols-[200px_1fr] xl:grid-cols-[210px_1fr] 2xl:grid-cols-[220px_1fr]',
        highlighted ? 'ring-primary shadow-lg ring-2' : 'hover:shadow-md',
        soldOut && 'opacity-60',
      )}
    >
      <PhotoStrip
        photos={hotel.photos}
        alt={hotel.name}
        className="aspect-[4/3] sm:aspect-auto sm:h-full"
      />
      {onToggleWishlist ? (
        <button
          type="button"
          onClick={onToggleWishlist}
          aria-label={wishlisted ? 'Remove from wishlist' : 'Save to wishlist'}
          aria-pressed={wishlisted}
          className="absolute top-3 left-3 z-10 rounded-full bg-white/90 p-2 shadow-sm transition hover:scale-105 dark:bg-slate-900/80"
        >
          <Heart
            className={cn(
              'size-4',
              wishlisted ? 'fill-rose-500 text-rose-500' : 'text-slate-700 dark:text-slate-200',
            )}
          />
        </button>
      ) : null}
      <div className="flex min-w-0 flex-1 flex-col justify-between gap-2.5 p-3.5 sm:p-4">
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0 flex-1">
            <div className="text-muted-foreground flex flex-wrap items-center gap-1.5 text-xs font-medium">
              <Stars count={hotel.star_category} />
              <span>{titleCase(hotel.property_type)}</span>
              {hotel.featured ? <Badge variant="info">Featured</Badge> : null}
            </div>
            <h3 className="text-foreground mt-1 line-clamp-2 text-base font-bold tracking-tight sm:text-lg">
              <Link to={href} className="after:absolute after:inset-0 focus-visible:underline">
                {hotel.name}
              </Link>
            </h3>
            <p className="text-muted-foreground mt-0.5 flex items-center gap-1 text-xs sm:text-sm">
              <MapPin className="size-3.5 shrink-0" /> {hotel.city}
              {hotel.distance_km !== null ? (
                <span className="truncate">· {hotel.distance_km} km from centre</span>
              ) : null}
            </p>
          </div>
          <RatingPill rating={hotel.rating_avg} count={hotel.rating_count} size="sm" stacked />
        </div>
        {hotel.distance_from_user_km !== null ? (
          <p className="text-primary flex items-center gap-1 text-xs font-semibold sm:text-sm">
            <Navigation className="size-3.5 shrink-0" /> {hotel.distance_from_user_km} km away from
            you
          </p>
        ) : null}
        <div className="flex flex-wrap gap-1.5 py-0.5">
          {hotel.free_cancellation ? (
            <Badge variant="success" className="text-xs">
              <BadgeCheck className="size-3 shrink-0" /> Free cancellation
            </Badge>
          ) : null}
          {hotel.breakfast_available ? (
            <Badge variant="outline" className="text-xs">
              <Coffee className="size-3 shrink-0" /> Breakfast option
            </Badge>
          ) : null}
          {hotel.couple_friendly ? (
            <Badge variant="outline" className="text-xs">
              Couple-friendly
            </Badge>
          ) : null}
          {hotel.pay_at_hotel ? (
            <Badge variant="outline" className="text-xs">
              Pay at hotel
            </Badge>
          ) : null}
        </div>
        <div className="border-border/40 mt-auto flex items-end justify-between gap-3 border-t pt-1">
          <div className="min-w-0 flex-1 text-xs">
            {soldOut ? (
              <span className="text-destructive font-semibold">Sold out for your dates</span>
            ) : hotel.rooms_left ? (
              <span className="text-destructive font-semibold">
                Only {hotel.rooms_left} left at this price
              </span>
            ) : hotel.room_type ? (
              <span className="text-muted-foreground block truncate">{hotel.room_type}</span>
            ) : null}
          </div>
          {hotel.from_price !== null ? (
            <div className="shrink-0 text-right whitespace-nowrap">
              <div className="text-foreground text-lg font-extrabold tracking-tight sm:text-xl">
                {formatINR(hotel.from_price)}
              </div>
              <div className="text-muted-foreground text-[11px] sm:text-xs">
                per night · + taxes
              </div>
            </div>
          ) : null}
        </div>
      </div>
    </article>
  )
}
