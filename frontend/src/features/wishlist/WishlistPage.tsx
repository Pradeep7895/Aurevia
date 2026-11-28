import { Heart, Trash2 } from 'lucide-react'
import { Link } from 'react-router'

import { RatingPill, Stars } from '@/components/rating'
import { EmptyState, ErrorState } from '@/components/states'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { useToggleWishlist, useWishlist } from '@/features/wishlist/api'

export function WishlistPage() {
  const { data, isPending, error, refetch } = useWishlist()
  const toggle = useToggleWishlist()
  return (
    <div className="mx-auto w-full max-w-[2200px] px-4 py-10 sm:px-6 lg:px-10 2xl:px-14">
      <h1 className="text-2xl font-bold tracking-tight">Wishlist</h1>
      <div className="mt-6 grid gap-5 sm:grid-cols-2 lg:grid-cols-[repeat(auto-fill,minmax(285px,1fr))]">
        {error ? (
          <ErrorState error={error} onRetry={() => void refetch()} />
        ) : isPending ? (
          Array.from({ length: 3 }).map((_, i) => <Skeleton key={i} className="h-64 rounded-2xl" />)
        ) : data?.length ? (
          data.map((h) => (
            <article
              key={h.hotel_id}
              className="bg-card relative overflow-hidden rounded-2xl border"
            >
              <div className="bg-muted aspect-[4/3]">
                {h.photo ? (
                  <img src={h.photo} alt="" className="size-full object-cover" loading="lazy" />
                ) : null}
              </div>
              <div className="grid gap-2 p-4">
                <Stars count={h.star_category} />
                <h2 className="font-bold">
                  <Link to={`/hotels/${h.slug}`} className="after:absolute after:inset-0">
                    {h.name}
                  </Link>
                </h2>
                <p className="text-muted-foreground text-sm">{h.city}</p>
                <RatingPill rating={h.rating_avg} count={h.rating_count} size="sm" />
              </div>
              <Button
                variant="secondary"
                size="icon"
                className="absolute top-3 right-3 z-10"
                aria-label={`Remove ${h.name}`}
                onClick={() => toggle.mutate({ hotelId: h.hotel_id, saved: true })}
              >
                <Trash2 />
              </Button>
            </article>
          ))
        ) : (
          <div className="col-span-full">
            <EmptyState
              icon={Heart}
              title="No saved hotels yet"
              description="Tap the heart on any hotel to save it here."
              action={
                <Button asChild>
                  <Link to="/search">Explore hotels</Link>
                </Button>
              }
            />
          </div>
        )}
      </div>
    </div>
  )
}
